# Mini UEBA — Database Layer Design

Companion to `architecture.md`. This document covers the schema defined in
[`db/postgres/schema.sql`](../db/postgres/schema.sql) and
[`db/clickhouse/schema.sql`](../db/clickhouse/schema.sql): table-by-table rationale, index
strategy, partitioning, retention, example rows, and how each analyst-facing view is meant to
query this data.

**The one-line split:** PostgreSQL holds anything transactional and low-volume — tenants, users,
config, workflow state. ClickHouse holds anything event-scale — raw/normalized events,
detections, evidence, correlation, rollups. Postgres is never the event warehouse; `file_import_jobs`
tracks *that a file was uploaded and what happened*, not the events inside it.

---

## 1. PostgreSQL — table-by-table

| Table | Purpose |
|---|---|
| `tenants` | Multi-tenant root. Every other Postgres table (and every ClickHouse row) carries a `tenant_id` that traces back here. |
| `permissions` | Global, static capability catalog (`alerts.view`, `alerts.disposition`, `cases.manage`, `admin.connectors`, `admin.rules`, `admin.users`). Not tenant-scoped — it's the fixed vocabulary roles are built from. |
| `roles` / `role_permissions` | A role is a named bundle of permissions, either built-in (`tenant_id IS NULL`, e.g. admin/analyst/viewer) or tenant-custom. One role per user in MVP (`users.role_id`) — kept simple on purpose; a `user_roles` bridge table is the natural extension if multi-role-per-user is ever needed, not built preemptively. |
| `users` | Login identity, scoped to a tenant, with a display name and status. |
| `api_keys` | Machine/service credentials (e.g. a webhook sender's key). Stores only a hash and a display prefix — never the raw key. |
| `parser_profiles` | A named parser configuration (`evtx_xml`, `clixml`, `syslog_rfc5424`, `snmp_trap_v2c`, `webhook_generic_json`) with its field-mapping rules. Built-in ones are shared (`tenant_id IS NULL`); a tenant can add custom mappings for an oddball source. |
| `source_systems` | The connector registry: one row per configured syslog listener, SNMP trap target, webhook endpoint, WEC subscription, or upload channel. This is what the Admin panel's "connectors" screen lists and edits. |
| `connector_credentials` | Non-secret metadata about a connector's credential (type, rotation/expiry, and a **reference** into an external secret store). Actual secrets never touch this database. |
| `rule_definitions` | The detection rule catalog — ported 1:1 from the current tool's `getDefaultSettings()` (A1–A5, P1–P4, L1–L2, X1–X3, R1), seeded as built-ins (`tenant_id IS NULL`). |
| `rule_configurations` | Per-tenant overrides of a rule definition: enabled flag, threshold, window, severity override, and a **`params` JSONB** column for schema-driven extra settings (e.g. A2's off-hours start/end + tz offset, P1's escalation window, global `min_confidence`). This *is* the Settings view's data; the worker applies `params` via `RuleConfig.extra`. See detection-correlation.md → "Schema-driven settings". |
| `saved_searches` | A named filter set for the Events or Alerts view, owned by a user, optionally shared tenant-wide. |
| `user_preferences` | Per-user UI preferences (theme, default landing view, page size, timezone) — one row per user. |
| `cases` | Incidents: a title/description/status/severity wrapper an analyst uses to bundle related alerts into one investigation narrative. This is what makes "multi-source investigations" concrete. |
| `alert_dispositions` | Workflow state for a detection living in ClickHouse — `open` / `acknowledged` / `investigating` / `true_positive` / `false_positive` / `closed`, plus assignment and notes. Keyed by `detection_id` (text, matches ClickHouse `detections.id`), **not** a real foreign key since it crosses databases. |
| `case_alerts` | Join table: which detections (by id) are attached to which case. |
| `case_notes` | Free-text investigation log entries within a case — the running narrative an analyst builds while working an incident. |
| `report_definitions` / `report_runs` | A saved report configuration (type + parameters + optional cron schedule) and its execution history/output reference. |
| `file_import_jobs` | Bookkeeping for a file upload: status, row/event count, error message. **Never stores the parsed events** — those go straight to ClickHouse. |
| `source_health` | One row per connector: current status/last-seen snapshot for the Admin panel's health indicator. A snapshot, not a time series — see `source_ingest_metrics` in ClickHouse for history. |
| `dashboard_presets` | Saved dashboard layouts, either a personal preset or a tenant-wide default (`user_id IS NULL`). |

**Operational / hardening tables (created by startup migrations):**

| Table | Purpose |
|---|---|
| `user_scopes` | Fine-grained visibility scopes per user (`source_type` / `host` / `cidr` / `connector`). A non-admin with scopes sees only matching data (allow-list, OR semantics); no scopes = unrestricted; admin bypasses. Enforced on rows **and** aggregates, fail-closed. |
| `audit_log` | Append-only audit of security/behavior actions: login outcomes, user create/enable/disable/password/unlock, rule settings, suppressions, incident flags, retention/archive/delivery. Carries `actor_user_id` + `actor_email`. |
| `item_suppressions` | Soft-suppression of individual alerts/events: `deleted` (hidden from all views, admin) or `muted` (hidden from default views, reversible), optional `muted_until`. Lives in Postgres so it survives ClickHouse re-derivation. |
| `event_flags` | Manual **incident** promotion — a reversible per-event status/flag (not a new alert, not a case). Drives the `INCIDENT` badge and the "Incidents only" filter. |
| `login_throttle` | Failed-login sliding-window counter + `locked_until` (per lowercased email). Powers the lockout + admin unlock. |
| `service_heartbeats` | Real liveness beats written by the detection worker and each collector (via python-ingest); read by `/internal-health`. |
| `retention_policies` / `retention_runs` | Per-tenant/source retention rules, and the execution log of each reconcile (scheduled or manual): status, counts, error. |
| `report_deliveries` | Log of report drops to object storage (kind, trigger, status, object URI, rows, error). |
| `webhook_delivery_dedup` | Idempotency guard for webhook intake. |

**Why roles/permissions aren't more elaborate:** a full policy-engine (attribute-based access,
per-resource ACLs) is the kind of "enterprise clutter" this product should avoid. Role → bundle of
permissions, one role per user, is enough for an analyst/admin/viewer split and can grow into
something fancier only if a real multi-role need shows up.

---

## 2. ClickHouse — table-by-table

| Table | Purpose |
|---|---|
| `raw_events` | Durable, mostly-untouched archive of everything received, before normalization. Exists for re-parsing after a parser bug fix, and for a short compliance window — not for day-to-day queries. |
| `normalized_events` | The canonical event model (see §3). Backs the Events view timeline, the Users/entity view, and every correlation/pivot lookup. This is the table the product lives on. |
| `detections` | One row per alert (Alerts view). `ReplacingMergeTree` lets `last_seen`/`event_count` extend as more matching events arrive within a rule's window, instead of spawning duplicate alert rows. |
| `detection_evidence` | Explicit join table: which `normalized_events.event_uid`s make up a given detection's evidence, with a role (`anchor` vs `supporting`). Makes "evidence event list" a real, queryable relationship instead of just an array column. |
| `detection_evidence_by_event` | Reverse-lookup twin of the above (kept in sync by a materialized view), so clicking any event in the Events view can immediately show "this event is part of Alert X" — a drill-down direction the current single-file tool doesn't support today. |
| `correlation_edges` | Materialized event-to-event relationships (shared user/host/ip, sequence, rule-linked) for reconstructing an investigation chain without recomputing it. Ad-hoc pivoting (the live correlation panel) queries `normalized_events` directly — this table is for relationships worth persisting and reusing. |
| `event_rollups_hourly` / `event_rollups_daily` | Pre-aggregated counts (by tenant/source/severity/category) so Dashboard widgets never scan raw event volume. Hourly for recent/fine-grained charts, daily for long-range trend views. |
| `top_entities_rollups` | Daily per-entity (user/host/ip) summary — event count, alert count, worst severity seen, last-seen — powering the Users view's "most active / riskiest" lists instantly. |
| `source_ingest_metrics` | Per-connector ingest volume/error time series for the Admin panel's health charts (current-status snapshot lives in Postgres `source_health`; this is the history behind it). |
| `ingest_errors` | Dead-letter table (added by ingest startup migrations): parse/normalization failures with reason + raw fragment, 90-day TTL. Belt-and-suspenders pruning also runs in retention. |

---

## 3. Canonical Event Model (`normalized_events`)

Every source — file upload, webhook, syslog, SNMP, Windows/WEC, future Sysmon — is normalized
into the same row shape before it's queryable. This is the whole point of the model: the Events
view, Users view, and correlation panel never need source-specific logic.

Field groups:
- **Identity/lineage**: `tenant_id`, `event_uid`, `raw_id`, `source_type`, `vendor`, `product`, `parser_name`, `parser_version` — always know exactly what parsed this and from where.
- **Time**: `event_time` (when it happened) vs. `ingest_time` (when the platform saw it) — kept distinct because ingestion lag itself is diagnostic (see `source_ingest_metrics`).
- **Classification**: `severity`, `category` — drives the same badge colors and category pills the current tool already renders.
- **Investigation-relevant identity**: `host`, `user`, `src_ip`, `dst_ip`, `event_id` (source-native code, e.g. Windows `4625`) — the exact set of fields the current tool's rules (A1–R1) and correlation panel pivot on.
- **Human-readable**: `title`, `message`.
- **Evidence**: `raw_event` (denormalized copy of the original payload, for instant "expand raw details" without a join) and `normalized_json` (full structure, including source-specific extracted fields like `logon_type`/`auth_package`/`target_user` that don't deserve their own column).
- **Correlation/entity plumbing**: `entity_keys` (e.g. `['user:jsmith','host:WIN10-042','ip:203.0.113.44']`) and `correlation_keys` (the pivot vocabulary the correlation engine matches on) — both `Array(String)`, both bloom-filter indexed, so "everything touching this user" is a fast lookup, not a table scan.
- **Tags**: free-form, for future labeling (e.g. `"logon-failure"`, `"after-hours"`) without a schema change.

---

## 4. Index Strategy

**PostgreSQL:** primary keys and unique constraints are indexed automatically; every foreign key
that's queried directly (not just joined) gets an explicit `btree` index — `tenant_id` on every
tenant-scoped table (multi-tenant isolation is the single most common filter), plus the
composite indexes analysts actually hit: `(tenant_id, disposition)` on `alert_dispositions`,
`(tenant_id, status)` on `cases`/`file_import_jobs`, `(tenant_id, user_id)` on `saved_searches`.
`case_alerts.detection_id` is indexed on its own for the reverse question ("which case is this
alert attached to").

**ClickHouse:** there's no secondary-index concept like Postgres — the physical sort order
(`ORDER BY`) *is* the primary index, so it's chosen for the single most common access pattern per
table, and **data-skipping indexes** cover the rest of the required filters:

- `normalized_events`: physically ordered `(tenant_id, event_time, event_uid)` — the dominant
  pattern is "give me a time range for this tenant" (Events view timeline, correlation window).
  `bloom_filter` skip indexes on `host`, `user`, `src_ip`, `dst_ip`, `event_id`, `entity_keys`,
  `correlation_keys` make equality/`IN`/`has()` lookups on those columns fast without needing them
  in the primary key. `set`-type indexes on `severity`, `category`, `source_type` exploit their
  low cardinality.
- `detections`: ordered `(tenant_id, id)` for correct de-duplication (see §5), with `set`/`bloom_filter`
  skip indexes on `rule_code`, `severity`, `affected_user`, `affected_host`, `affected_ip` — exactly
  the columns the Alerts view filters on.
- `correlation_edges`: ordered `(tenant_id, src_event_uid, relationship_type, dst_event_uid)` with
  a `bloom_filter` on `pivot_value` for "show me everything connected via IP 203.0.113.44."

This satisfies every filter column the brief calls out (`tenant_id`, `event_time`, `source_type`,
`host`, `user`, `src_ip`, `dst_ip`, `severity`, `category`, `event_id`, `rule_name`) without trying
to cram all of them into one physical sort order, which isn't possible in ClickHouse anyway.

---

## 5. ORDER BY / PARTITION BY Recommendations

| Table | PARTITION BY | ORDER BY | Why |
|---|---|---|---|
| `raw_events` | `toYYYYMM(ingest_time)` | `(tenant_id, ingest_time, raw_id)` | Monthly partitions make the 90-day TTL a cheap partition-drop, not a row-by-row delete. |
| `normalized_events` | `toYYYYMM(event_time)` | `(tenant_id, event_time, event_uid)` | Time-range scans dominate every view; monthly partitions keep the 13-month TTL cheap. |
| `detections` | `toYYYYMM(first_seen)` | `(tenant_id, id)` | **Trade-off, made deliberately**: `ReplacingMergeTree` de-duplicates on the `ORDER BY` tuple, so `id` must be the key alone — putting `last_seen` in the sort key would break de-dup (two versions of the same alert would look like different rows). Alert volume per tenant per month is orders of magnitude smaller than raw events, so a full per-tenant scan-and-sort for "recent alerts" is cheap in practice; the `proj_by_recency` PROJECTION additionally keeps a `(tenant_id, last_seen, severity)`-sorted physical copy so that default query doesn't even need the scan-and-sort. |
| `detection_evidence` | `toYYYYMM(event_time)` | `(tenant_id, detection_id, event_time)` | Evidence is always fetched per-detection, chronologically. |
| `correlation_edges` | `toYYYYMM(created_at)` | `(tenant_id, src_event_uid, relationship_type, dst_event_uid)` | Symmetric insertion (both directions stored) means this is always a primary-key-prefixed lookup regardless of which event you pivoted from. |
| `event_rollups_hourly` | `toYYYYMM(bucket_start)` | `(tenant_id, bucket_start, source_type, severity, category)` | Matches how the Dashboard groups/filters. |
| `event_rollups_daily` | `toYYYYMM(bucket_start)` | same shape as hourly | Long-range trend charts, same grouping. |
| `top_entities_rollups` | `toYYYYMM(bucket_start)` | `(tenant_id, bucket_start, entity_type, entity_value)` | Direct hit for "top users today" / "this host's history." |
| `source_ingest_metrics` | `toYYYYMM(bucket_start)` | `(tenant_id, source_system_id, bucket_start)` | Per-connector time series, queried per-connector. |

---

## 6. Retention Strategy

| Store | Retention | Mechanism | Rationale |
|---|---|---|---|
| `raw_events` | 90 days | `TTL ingest_time + INTERVAL 90 DAY DELETE` | Bulky (full original payloads); value is re-parsing/debugging and a short compliance window, not long-term analysis. |
| `normalized_events` | 13 months | `TTL event_time + INTERVAL 13 MONTH DELETE` | Covers a full year plus buffer for month-over-month/seasonal comparison — the working set for investigation. |
| `detections` | 24 months | `TTL first_seen + INTERVAL 24 MONTH DELETE` | Alert *history* is small and valuable well past the point the underlying raw events have aged out — an analyst should still be able to see "we had a brute-force alert on this account 18 months ago" even if the raw logon events behind it are gone. |
| `detection_evidence` | 24 months (matches `detections`) | `TTL event_time + INTERVAL 24 MONTH DELETE` | Kept alongside its parent detection; if the referenced `normalized_events` row has already aged out, the detection's own `evidence_summary` text still tells the story. |
| `correlation_edges` | 13 months (matches `normalized_events`) | `TTL created_at + INTERVAL 13 MONTH DELETE` | An edge is meaningless once both endpoint events are gone. |
| `event_rollups_hourly` | 90 days | `TTL bucket_start + INTERVAL 90 DAY DELETE` | Superseded by daily rollups beyond the short-term window. |
| `event_rollups_daily` | 3 years | `TTL bucket_start + INTERVAL 3 YEAR DELETE` | Tiny (one row per tenant/day/source/severity/category) — cheap to keep for long-range trend dashboards. |
| `top_entities_rollups` | 2 years | `TTL bucket_start + INTERVAL 2 YEAR DELETE` | Same reasoning as daily rollups. |
| `source_ingest_metrics` | 90 days | `TTL bucket_start + INTERVAL 90 DAY DELETE` | Operational telemetry, not investigation data. |
| PostgreSQL (all tables) | Indefinite, with one exception | — | Control-plane data (tenants/users/config/cases) is low-volume and valuable indefinitely. `file_import_jobs` is the one table that's naturally log-shaped and should get a simple periodic cleanup job (e.g., prune rows older than 1 year) since it's bookkeeping, not the events it describes. `source_health` never grows — it's one row per connector, overwritten in place. |

**Raw vs. normalized retention is deliberately split** (90 days vs. 13 months) because they serve
different jobs: raw payloads are bulky and mostly needed right after ingestion (to debug a parser
issue); normalized events are what analysts actually investigate against and need to survive much
longer. Collapsing them into one retention policy would either bloat storage (keeping raw for 13
months) or cripple investigations (deleting normalized data after 90 days).

---

## 7. Example Rows

**Normalized event** (a Windows failed-logon, from a file upload):

```json
{
  "tenant_id": "b3f1e2a0-1234-4a11-9c33-000000000001",
  "event_uid": "evt_01J3K9X7QK3R6ZC8",
  "raw_id": "raw_01J3K9X6F0HZC8",
  "source_type": "file_upload",
  "vendor": "microsoft",
  "product": "windows_security",
  "parser_name": "evtx_xml",
  "parser_version": "1.0.0",
  "event_time": "2026-07-21T22:14:03.512Z",
  "ingest_time": "2026-07-22T08:02:11.004Z",
  "severity": "medium",
  "category": "Authentication",
  "host": "WIN10-FIN-042",
  "user": "jsmith",
  "src_ip": "203.0.113.44",
  "dst_ip": "",
  "event_id": "4625",
  "title": "Failed Logon",
  "message": "An account failed to log on. Logon Type: 3, Account Name: jsmith, Source Network Address: 203.0.113.44",
  "raw_event": "<Event xmlns=\"...\"><System><EventID>4625</EventID>...</System>...</Event>",
  "normalized_json": "{\"logon_type\":\"3\",\"auth_package\":\"NTLM\",\"target_user\":\"jsmith\",\"record_id\":\"918273\"}",
  "entity_keys": ["user:jsmith", "host:WIN10-FIN-042", "ip:203.0.113.44"],
  "correlation_keys": ["user:jsmith", "ip:203.0.113.44", "host:WIN10-FIN-042", "eventid:4625"],
  "tags": ["logon-failure"]
}
```

**Detection** (an A1 brute-force alert built from six of the above):

```json
{
  "id": "det_01J3K9XBFQZC8R7",
  "tenant_id": "b3f1e2a0-1234-4a11-9c33-000000000001",
  "rule_code": "A1",
  "rule_name": "Brute Force Detected",
  "severity": "Critical",
  "confidence": 0.92,
  "first_seen": "2026-07-21T22:10:01.000Z",
  "last_seen": "2026-07-21T22:14:03.512Z",
  "affected_user": "jsmith",
  "affected_host": "WIN10-FIN-042",
  "affected_ip": "203.0.113.44",
  "evidence_summary": "6x EventID 4625 from 203.0.113.44 within 10 min",
  "recommended_action": "Block source IP, investigate account. Consider lockout policy review.",
  "matching_event_ids": ["evt_01J3K9X7QK3R6ZC8", "evt_01J3K9X7QK3R6ZC9", "evt_01J3K9X7QK3R6ZCA", "evt_01J3K9X7QK3R6ZCB", "evt_01J3K9X7QK3R6ZCC", "evt_01J3K9X7QK3R6ZCD"],
  "event_count": 6
}
```

(with matching `detection_evidence` rows: one per `event_uid` above, `detection_id =
'det_01J3K9XBFQZC8R7'`, `role = 'anchor'` for the last one and `'supporting'` for the rest.)

**Correlation edge** (linking that brute-force sequence's final failed logon to a successful
logon moments later — same user, same IP, worth flagging as a possible successful compromise
after repeated attempts):

```json
{
  "tenant_id": "b3f1e2a0-1234-4a11-9c33-000000000001",
  "edge_id": "edge_01J3K9XC0M7T22",
  "src_event_uid": "evt_01J3K9X7QK3R6ZCD",
  "dst_event_uid": "evt_01J3K9X9M7T22AB",
  "relationship_type": "same_ip",
  "relationship_confidence": 0.85,
  "pivot_value": "203.0.113.44",
  "window_seconds": 240,
  "src_event_time": "2026-07-21T22:14:03.512Z",
  "created_at": "2026-07-21T22:14:05.000Z"
}
```

(stored twice — this row, plus its mirror with `src_event_uid`/`dst_event_uid` swapped — so a
lookup from either event finds the relationship directly.)

---

## 8. How This Supports the Existing Mini UEBA Workflows

- **Dashboard** — reads `event_rollups_hourly`/`event_rollups_daily` for the summary cards
  (counts by severity/category over the selected window) and `top_entities_rollups` for "most
  active/riskiest entities" — no scan of raw event volume required, matching the instant load the
  current tool already gives on small datasets.
- **Alerts view** — `SELECT ... FROM detections WHERE tenant_id = ? [AND severity = ? AND rule_code = ?] ORDER BY last_seen DESC` (served by the `proj_by_recency` projection). `python-api` merges in
  `disposition`/`assigned_to` from Postgres `alert_dispositions` and any `case_alerts` links in
  application code — no cross-database join needed, and no risk of a dual-write sync bug between
  the two stores.
- **Events view** — `SELECT ... FROM normalized_events WHERE tenant_id = ? AND event_time BETWEEN ? AND ? [AND category = ? AND source_type = ? AND severity = ? AND host = ? AND user = ?]
  ORDER BY event_time` — a direct match for the current tool's category pills, channel dropdown,
  and severity filter. `raw_event` gives instant "expand raw details" without touching `raw_events`.
- **Users/entity view** — `top_entities_rollups` for the summary list; drilling into one user runs
  `SELECT ... FROM normalized_events WHERE tenant_id = ? AND has(entity_keys, 'user:jsmith') ORDER BY event_time` for their full timeline — the same mental model as today's `showUserDetail()`.
- **Correlation panel** — the live pivot-and-window click still queries `normalized_events`
  directly (`has(correlation_keys, 'ip:203.0.113.44')` within a time window), preserving the exact
  user/ip/host/eventid pivot vocabulary the analyst already knows. `correlation_edges` adds a new
  capability without changing that flow: once a relationship has been identified, it's saved as an
  edge so reconstructing a multi-hop chain later doesn't mean re-running every pivot from scratch.
- **Settings view** — `rule_definitions` + `rule_configurations` map 1:1 onto the current tool's
  rule list (A1–R1, enable/threshold/window), now persisted per tenant instead of in memory.
- **Evidence drill-down** — `detection_evidence` makes "which events prove this alert" an explicit,
  queryable relationship (not just an array to eyeball), and `detection_evidence_by_event` adds a
  drill-down direction the current tool doesn't have at all: click any event in the Events view and
  see which alert(s) it contributed to.
- **Cases/incidents** — `cases` + `case_alerts` + `case_notes` let an analyst bundle alerts from
  different sources and rules into one incident with a running narrative — this is what makes
  "multi-source investigations" a first-class, savable thing rather than something held in the
  analyst's head across browser tabs.
