# Mini UEBA — Next-Generation Architecture (Phase 1: Foundation)

> Scope of this document: architecture + repo foundation only. No detection logic, UI, or
> ingestion code is being rewritten yet — this is the skeleton the next phases build on.

> **⚠ Current-state note.** This is the original *foundation* design. The system has since been
> built out and validated well beyond it. For the **canonical current-state architecture**
> (services, data model, endpoints, maturity matrix, diagrams) see
> **[`docs/ARCHITECTURE_bilingual.md`](docs/ARCHITECTURE_bilingual.md)**. Key deltas from this
> foundation doc that are now live:
> - **Redis removed** — detection is poll-based by design; there is no queue/broker.
> - **MinIO** added — object-storage archive (`archive-then-delete`, fail-safe) + report delivery.
> - **Real auth** (PBKDF2 via python-api) with disabled-account handling, **failed-login lockout**
>   (anti-enumeration + admin unlock), and **scoped RBAC/ABAC** (`user_scopes`, fail-closed on rows
>   *and* aggregates).
> - **Real heartbeats** (worker + collectors) → honest health (`up/idle/degraded/down/inferred`).
> - **Retention** with an internal scheduler + audited runs; **audit_log** across security actions.
> - **Investigation UX**: soft **delete/mute** (`item_suppressions`), **multi-select + bulk actions**,
>   manual **incident** promotion (`event_flags`), **in-place live updates**, **dark/light theme**,
>   and **quick message drafting** (email/WhatsApp, copy-only).
> - **Detection settings are schema-driven** (`rule_configurations.params` JSONB + a per-rule popup;
>   e.g. A2 off-hours window, P1 escalation window), applied by the worker.
> - Collectors: live **syslog** + **SNMP v1/v2c** (v3 safely rejected); **WEC** ingest seam done, the
>   live WS-Man reader is environment-blocked (Windows host).

## 0. What this preserves from the current tool

The current tool (`index.html`, single-file, client-side only) already has the right analyst
model. Everything in this design is a **server-side re-platforming of that exact model**, not a
redesign:

| Current tool (client-side JS)                                          | New platform (server-side)                                             |
|--------------------------------------------------------------------------|--------------------------------------------------------------------------|
| `getEventInfo()` / `EVENT_CATALOG` map                                   | `services/parsers/event_catalog.py` — same ID → title/category/severity map |
| `parseXML` / `parseClixml` / `decodeClixml`                              | `services/parsers/` — ported 1:1 into Python                            |
| `runDetection(events, settings)` — rules A1 (brute force), A2 (off-hours), A3 (impossible travel), A4 (pass-the-hash), ... | `services/detection/rules/*.py` — same rule IDs, same thresholds/windows, now running continuously against stored data instead of once per upload |
| `openCorrelationPanel` / `runCorrelation` — pivot on user/ip/host/eventid within a time window, client-side array filter | `services/detection/correlation/pivot_engine.py`, exposed via `POST /api/v1/correlation` — identical pivot model, now a ClickHouse query |
| Dashboard / Alerts / Events / Users / Settings views (`showView`)        | Same five views, rendered by `frontend-php`, data fetched from `python-api` |
| Settings view (rule thresholds, category/channel pills), stored in memory/localStorage | Same settings UI, persisted in PostgreSQL, editable per tenant |
| `.xml` file upload (`file-input`, `handleFiles`)                         | Same upload UX in `frontend-php`, proxied to `python-ingest`, parsed with the same parser code |

The analyst should not be able to tell, from the UI alone, that anything moved server-side —
except that data now persists, datasets can be larger, and new live sources feed the same views.

---

## 1. High-Level Architecture

### Why each service exists

- **`frontend-php` (php-web)** — Everything the analyst and admin see: Dashboard, Alerts, Events,
  Users, Correlation panel, Settings, Reports, and the Admin panel (connectors, accounts). Owns
  authentication/session and all "control plane" CRUD. PHP was chosen because it's the team's
  fastest path to a solid, boring, form-and-table-heavy web UI with mature auth/session/RBAC
  patterns — exactly what this product needs, nothing more.

- **`python-api`** — The *only* thing `frontend-php` talks to for event/alert/user/correlation
  data. A thin, read-mostly query service in front of ClickHouse (event data) and parts of
  Postgres (alert workflow state, rule settings). This is a deliberate **BFF (backend-for-frontend)
  boundary**: PHP never touches ClickHouse directly, so the analytical engine can evolve
  independently of the UI.

- **`python-ingest`** — Receives data from file upload (proxied by PHP), webhooks, and normalizes
  it into the canonical event schema. It is the single front door for turning "raw source data"
  into "normalized events" — every source, no matter how different, ends up going through the
  same normalization step before anything is stored.

- **Parser modules (`services/parsers`)** — A shared, source-agnostic library (EVTX/XML, CLIXML,
  syslog, SNMP trap, webhook JSON) used by `python-ingest`. Kept as a library rather than
  duplicated per-collector logic, ported directly from the existing JS parsing functions.

- **Detection / correlation workers (`services/detection`)** — Consume normalized events off the
  queue, run the rule engine (ported A1–A4 and future rules) to produce Alerts, and serve the
  correlation pivot logic used by `python-api`. Kept as workers (not inline in ingest) so
  detection latency and ingestion throughput scale independently.

- **PostgreSQL** — Transactional, low-volume, relational: tenants, users/roles, sessions, rule
  configuration, connector configs, alert workflow state (ack/assign/status), report definitions.

- **ClickHouse** — High-volume, append-mostly, analytical: raw payloads, normalized events, alert
  evidence, rollups for dashboard counts. Built for "give me every event for this user in this
  window" queries, which is exactly what the correlation panel and dashboard need.

> **Note on Redis / a queue.** Earlier drafts of this document described a Redis
> broker/cache. **It is not part of the runtime and has been removed from the
> topology.** The MVP is deliberately poll-based: python-ingest writes normalized
> events straight to ClickHouse, the detection worker polls ClickHouse on an
> interval, and dashboards read ClickHouse directly (aggregates are cheap there).
> The diagrams below that still show a "Queue" node depict a *possible future*
> shape, not what runs today. If burst-buffering or a hot-read cache is ever
> justified by real load, it can be reintroduced — but it is not present now, and
> nothing implies it is (it is absent from compose and from platform health).

- **Collectors (`services/collectors`)** — Protocol-specific listeners (syslog, SNMP trap,
  Windows/WEC) that translate their protocol into HTTP batches to python-ingest. They do **not**
  parse or write to storage themselves — that stays centralized in `python-ingest` + `parsers`,
  so there is one normalization path to test and trust, not five.

### Boundary between PHP and Python (the one rule that matters)

> **PHP renders and controls access. Python owns everything that touches event data.**

- `frontend-php` never opens a connection to ClickHouse.
- `frontend-php` owns its own Postgres tables (accounts, sessions, tenants, report defs) and may
  also read specific config tables (rule settings, connector configs) that `python-api` also
  reads/writes — these are documented, schema-owned tables, not ad hoc cross-writes.
- Any request for event/alert/user/correlation data goes `frontend-php → python-api → (ClickHouse
  | Postgres)`, never direct.
- Any raw data (file, webhook, syslog, SNMP, Windows) goes into the platform only through
  `python-ingest` or a collector — never written to ClickHouse by anything else.

---

## 2. Service Map

```mermaid
graph TB
    subgraph Client
        A[Analyst / Admin Browser]
    end

    subgraph Presentation
        PHP[frontend-php<br/>UI · Auth · Admin · Reports]
    end

    subgraph "Application / API"
        API[python-api<br/>query + drill-down + correlation]
    end

    subgraph Ingestion
        ING[python-ingest<br/>upload + webhook + normalize]
        COL_SYS[collector-syslog]
        COL_SNMP[collector-snmp]
        COL_WEC[collector-windows-wec]
        PARSERS[(parsers library<br/>evtx/xml, clixml, syslog, snmp, webhook)]
    end

    subgraph Processing
        Q[(Redis / Queue)]
        DET[detection + correlation workers]
    end

    subgraph Storage
        PG[(PostgreSQL<br/>control plane)]
        CH[(ClickHouse<br/>event/alert data plane)]
    end

    A -->|HTTPS| PHP
    PHP -->|internal API, service token + user context| API
    PHP -->|upload proxy| ING
    PHP --- PG

    API --> CH
    API --> PG

    ING --> PARSERS
    ING --> Q
    COL_SYS --> Q
    COL_SNMP --> Q
    COL_WEC --> Q

    Q --> DET
    DET --> CH
    DET --> PG
    DET -.uses.-> PARSERS
```

Logical components and their role, restated plainly:

| Component | Type | Talks to | Never talks to |
|---|---|---|---|
| `php-web` | web app | `python-api` (internal), `postgres` (own tables), `python-ingest` (upload proxy) | `clickhouse` |
| `python-api` | internal API | `clickhouse`, `postgres` | collectors directly |
| `python-ingest` | ingest API | `parsers` (lib), `clickhouse`, `postgres` | — |
| parser modules | library | — (pure functions) | any network/db |
| detection/correlation workers | background workers | `clickhouse`, `postgres` | `php-web` directly |
| `postgres` | database | — | — |
| `clickhouse` | database | — | — |
| collectors (syslog/snmp/windows) | listeners | `python-ingest` (HTTP) | `clickhouse`, `postgres` |

---

## 3. Monorepo Structure

```
UEBA/
├── architecture.md                  ← this document
├── docker-compose.yml                ← local dev environment
├── frontend-php/                     ← php-web: UI, auth, admin, reports
│   ├── public/                       (nginx/php-fpm entrypoint, static assets)
│   ├── src/
│   │   ├── Views/                    (Dashboard, Alerts, Events, Users, Correlation, Settings, Admin)
│   │   ├── Api/                      (internal API client to python-api)
│   │   ├── Auth/                     (session, RBAC)
│   │   └── Reports/
│   ├── migrations/                   (Postgres tables owned by php-web)
│   └── composer.json
├── services/
│   ├── python-api/                   (query/drill-down/correlation API for php-web)
│   │   └── app/
│   │       ├── routers/              (events.py, alerts.py, correlation.py, entities.py, connectors.py)
│   │       ├── clickhouse/           (query builders)
│   │       └── auth/                 (internal service-token + user-context validation)
│   ├── python-ingest/                (file upload + webhook receivers, normalization entrypoint)
│   │   ├── receivers/                (file_upload.py, webhook.py)
│   │   └── normalize/
│   ├── parsers/                      (shared library: evtx_xml.py, clixml.py, syslog.py, snmp.py, webhook_json.py, event_catalog.py)
│   ├── detection/                    (rule engine + correlation engine, run as workers)
│   │   ├── rules/                    (a1_bruteforce.py, a2_offhours.py, a3_impossible_travel.py, a4_pass_the_hash.py, ...)
│   │   └── correlation/              (pivot_engine.py)
│   ├── collectors/
│   │   ├── syslog/                   (UDP/TCP 514 listener)
│   │   ├── snmp/                     (trap receiver)
│   │   └── windows-wec/              (WEC subscription reader — future-ready stub)
│   └── common/                       (shared config, db clients, canonical event model)
├── contracts/                        ← shared schemas so PHP/Python never drift
│   ├── openapi/internal-api.yaml     (python-api surface consumed by php-web)
│   └── schemas/
│       ├── canonical-event.schema.json
│       └── alert.schema.json
├── infra/
│   ├── docker/                       (per-service Dockerfiles)
│   └── env/.env.example
├── docs/
│   ├── legacy/                       (archived current standalone HTML tool, kept as reference)
│   └── migration-notes.md
├── tests/
│   ├── python/
│   ├── php/
│   └── fixtures/                     (real sample EVTX/CLIXML/syslog/SNMP/webhook payloads)
└── sample-data/
    ├── windows-events/
    ├── syslog/
    ├── snmp/
    └── webhook/
```

---

## 4. Local Development Setup

`docker-compose.yml` (repo root) brings up the full stack with one command:

```bash
docker compose up --build
```

Services: `postgres`, `clickhouse`, `python-api`, `python-ingest`, `collector-syslog`,
`collector-snmp`, `detection-worker`, `php-web`. `collector-windows-wec` is defined but disabled
by default (`profiles: ["wec"]`) since it needs a real WEC-forwarding Windows host to be useful
locally — it's a documented future-ready path, not a day-one requirement.

Bring it up with the optional profile:

```bash
docker compose --profile wec up --build
```

---

## 5. Data Flow Design

All four intake paths converge on the same normalization step and the same storage, so every
downstream view (dashboard, alerts, events, users, correlation) works identically regardless of
source.

```mermaid
flowchart LR
    subgraph Sources
        F[File upload<br/>.xml / EVTX / CLIXML]
        W[Webhook / API alert]
        S[Syslog]
        WIN[Windows hosts via WEC]
    end

    subgraph Entry
        PHPUP[php-web upload page]
        INGAPI[python-ingest: /upload, /webhook]
        COLSYS[collector-syslog]
        COLWEC[collector-windows-wec]
    end

    subgraph Normalize
        PARSE[parsers: evtx_xml / clixml / syslog / webhook_json]
        CANON[(canonical event v2<br/>contracts/schemas/canonical-event.schema.v2.json)]
    end

    Q[(Redis queue)]
    CH[(ClickHouse: raw + normalized events)]
    DET[detection workers]
    ALERTS[(ClickHouse/Postgres: alerts)]
    API[python-api]
    UI[frontend-php views:<br/>Dashboard / Alerts / Events / Users / Correlation]

    F --> PHPUP --> INGAPI
    W --> INGAPI
    S --> COLSYS --> Q
    WIN --> COLWEC --> Q
    INGAPI --> PARSE
    Q --> PARSE
    PARSE --> CANON --> CH
    CH --> DET
    DET --> ALERTS
    CH --> API
    ALERTS --> API
    API --> UI
```

Key point: syslog/SNMP/WEC push onto the **queue** first (they're push-based, bursty, and must
never block on parser availability); file upload and webhook go **synchronously** into
`python-ingest`, since the analyst is waiting for a result (matches today's "upload and see the
dashboard populate" experience).

---

## 6. Mermaid Diagrams

### 6.1 System Context

```mermaid
graph TB
    Analyst((Analyst / Admin))
    WinHosts[Windows Hosts / WEC Server]
    SyslogSrc[Syslog-emitting devices]
    SnmpSrc[SNMP devices]
    WebhookSrc[External alerting tools]

    subgraph Platform[Mini UEBA Platform]
        PHP[frontend-php]
        API[python-api]
        ING[python-ingest]
        COL[collectors]
        DET[detection/correlation workers]
        PG[(PostgreSQL)]
        CH[(ClickHouse)]
        Q[(Redis/Queue)]
    end

    Analyst -->|HTTPS: investigate, upload, configure| PHP
    PHP --> API --> CH
    API --> PG
    PHP --> PG
    PHP -->|upload proxy| ING
    WebhookSrc -->|HTTPS| ING
    SyslogSrc --> COL
    SnmpSrc --> COL
    WinHosts --> COL
    COL --> Q --> DET
    ING --> Q
    DET --> CH
    DET --> PG
```

### 6.2 Ingestion Flow

*(see §5 above — reproduced here as the canonical ingestion diagram)*

### 6.3 Query Flow (analyst investigation)

```mermaid
sequenceDiagram
    participant U as Analyst
    participant PHP as frontend-php
    participant API as python-api
    participant CH as ClickHouse
    participant PG as PostgreSQL

    U->>PHP: Open Alerts view
    PHP->>API: GET /api/v1/alerts?severity=high
    API->>CH: SELECT alert evidence + matching events
    API->>PG: fetch ack/assignment state
    API-->>PHP: alerts + evidence bundle
    PHP-->>U: render Alerts table (same badges/columns as today)

    U->>PHP: Click "Correlate" on an event
    PHP->>API: POST /api/v1/correlation {event_id, pivots:[user,ip], window_minutes:5}
    API->>CH: query events matching pivots within window
    API-->>PHP: related events + stats (event types, hosts, IPs)
    PHP-->>U: open correlation side-panel (unchanged UX)
```

### 6.4 Detection / Correlation Flow

```mermaid
flowchart LR
    CH[(ClickHouse: normalized events)]
    Q[(Redis: new-event queue)]
    WORKER[detection worker]
    RULES[rules: A1 brute force, A2 off-hours,<br/>A3 impossible travel, A4 pass-the-hash, ...]
    ALERTSTORE[(ClickHouse/Postgres: alerts)]
    APIQ[python-api: correlation endpoint]
    UIPANEL[frontend-php: correlation panel]

    CH --> Q --> WORKER --> RULES --> ALERTSTORE
    UIPANEL -->|pivot: user/ip/host/eventid + window| APIQ --> CH
```

---

## 7. API Boundary Definitions (PHP ↔ Python)

### Authentication model

- **User-facing auth** lives entirely in `frontend-php`: session cookie, RBAC (analyst/admin),
  tenant scoping. `python-api` is **not exposed publicly** — only reachable on the internal
  Docker/VPC network from `php-web`.
- **Service-to-service auth**: `frontend-php` calls `python-api` with a shared internal bearer
  token (HMAC-signed, rotated via env/secret store) plus signed headers carrying user context
  (`X-User-Id`, `X-Tenant-Id`, `X-Role`). `python-api` trusts these headers only when the bearer
  token is valid — it does not re-authenticate the end user.
- This is a standard BFF pattern: one public entrypoint (`php-web`), one trusted internal API.

### Internal API patterns

- REST/JSON, resource-oriented, versioned (`/api/v1/...`).
- Filters are **structured parameters**, not a query language — mirrors the existing UI filters
  (severity, category, channel, user/host/ip, time range, free-text search) exactly. No SQL/KQL
  ever reaches the browser or the PHP layer.
- **Payload contracts are versioned and carry `schema_version`.** The current shapes are
  canonical-event **v2**, alert **v2**, and correlation-response **v1** (the v1 event/alert schemas
  are deprecated but retained). See `docs/phase-2a-contract-notes.md` and
  `docs/legacy-parity-mapping.md`.

| Endpoint | Purpose | Mirrors today's UI |
|---|---|---|
| `GET /api/v1/events?from&to&severity&category&channel&q` | Events/log viewer timeline | `renderEvents()` filters |
| `GET /api/v1/events/{id}` | Raw event detail / expansion | `renderExpandedRow()` |
| `GET /api/v1/alerts?severity&rule` | Alerts view, filterable | `renderAlerts()` |
| `GET /api/v1/alerts/{id}` | Evidence bundle for drill-down | `buildAlertExpandPanel()` |
| `POST /api/v1/correlation` `{event_id, pivots[], window_minutes}` | Correlation panel | `runCorrelation()` |
| `GET /api/v1/entities/{user}` | Entity/user profile | `showUserDetail()` |
| `GET /api/v1/dashboard/summary` | Dashboard counts/cards | `renderDashboard()` |
| `GET/PUT /api/v1/settings/rules` | Rule thresholds/enable flags | Settings view |
| `GET/POST/PUT/DELETE /api/v1/connectors` | Syslog/SNMP/webhook/WEC connector config | Admin panel (new) |
| `POST /api/v1/ingest/upload` (proxied from `php-web`, served by `python-ingest`) — **implemented (Phase 2.5)** | File upload continuity | `handleFiles()` |
| `POST /api/v1/ingest/webhook`, `POST /api/v1/ingest/syslog` (served by `python-ingest`) — **implemented (Phase 2.5)** | Live webhook/syslog intake | (new) |

### Correlation endpoint contract (explicit, since it's the core UX)

```json
POST /api/v1/correlation
{
  "event_id": "evt_abc123",
  "pivots": ["user", "ip"],
  "window_minutes": 5
}
→
{
  "anchor_event": {...},
  "results": [ {...event...}, ... ],
  "stats": { "event_types": 4, "hosts": 2, "ips": 1, "alerted_count": 1 }
}
```

This is a direct server-side translation of `runCorrelation()` — same pivot vocabulary
(`user`/`ip`/`host`/`eventid`), same window-in-minutes concept, same stats block. The formal
response contract is `contracts/schemas/correlation-response.schema.v1.json`; the example above
stays illustrative.

---

## 8. Migration Strategy

**Preserved as-is (day one):**
- All five views (Dashboard, Alerts, Events, Users, Correlation).
- File upload as the primary way to get data in — now proxied to `python-ingest` instead of
  parsed in-browser, but the analyst clicks the same button and sees the same result.
- Rule IDs, thresholds, evidence text, and action recommendations for A1–A4 (and future rules) —
  ported 1:1 so alert output doesn't silently change meaning.
- The correlation pivot model (user/ip/host/eventid + time window) — same mental model, now
  backed by an indexed query instead of an in-memory array scan (this also removes today's
  practical dataset-size ceiling).

**Moves to backend services:**
- Parsing/decoding (EVTX/XML, CLIXML) → `services/parsers`.
- Detection and correlation execution → `services/detection` workers.
- All storage → ClickHouse (events/alerts) + PostgreSQL (config/workflow state), replacing
  in-browser memory and `localStorage`.
- Auth, multi-user access, multi-tenant scoping — didn't exist before, additive only.

**File upload continuity, concretely:**
1. Phase 1 (this phase): repo/infra scaffolding only, no behavior change — old standalone HTML
   file is archived under `docs/legacy/` as the reference implementation for parity testing.
2. Phase 2: `python-ingest` + `services/parsers` reach parity with the JS parser on the same
   sample files in `tests/fixtures/` (dashboard counts, alert counts, correlation results must
   match the old tool exactly on identical input).
3. Phase 3: `frontend-php` upload page goes live, proxying to `python-ingest`; old tool stays
   available read-only until analysts trust the new one.
4. Phase 4: live sources (webhook, syslog, SNMP, WEC) are layered on top of the now-proven
   normalization/detection/correlation pipeline — file upload keeps working unchanged throughout.

**Validation gate before cutover:** run the same sample EVTX/CLIXML files through both the old
tool and the new pipeline; dashboard totals, alert counts/evidence, and correlation results for a
fixed pivot event must match before the old tool is retired.

---

## 9. Product UX Continuity

**Must remain familiar:**
- One-click correlation: click an event → side panel opens instantly with pivot chips and a
  window selector, exactly like today.
- Evidence-first alerts: every alert expands into the matching raw events, never just a score.
- Fixed, at-a-glance dashboard — not a customizable widget builder.
- Category/channel filter pills and severity badges, not a filter-builder UI.
- ≤2 clicks from Dashboard to raw evidence for any alert or event.

**Can improve:**
- Data persists across sessions/logins instead of living only in the browser tab.
- Larger datasets — no more browser-memory ceiling on file size or event count.
- Live/streaming sources feed the same views file upload used to feed alone.
- Multiple analysts, roles, and saved investigations.
- Correlation can span multiple upload batches / time, not just one file's worth of events.

**Must NOT become enterprise clutter:**
- No raw query-language box (SQL/KQL/DSL) as the primary or default investigation surface.
- No mandatory multi-stage case-management workflow bolted onto every alert.
- No generic "SIEM-style" dashboard config builder replacing the current fixed, purposeful
  dashboard.
- No feature that adds a click to the current "event → correlate → evidence" path.
