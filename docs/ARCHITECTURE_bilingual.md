# Mini UEBA — Bilingual Architecture Document / מסמך ארכיטקטורה דו‑לשוני
*Derived from the actual repository, `docker-compose.yml`, and running stack. / נגזר ממצב המאגר, קובץ ה‑compose והמערכת הרצה בפועל.*

**Status legend / מקרא סטטוסים:** ✅ Verified (runtime‑validated) · 🟩 Implemented · 🟨 Partial · 🔒 Blocked (env prerequisite) · ⚪ Planned/Deferred

---

## 1. System Overview / סקירת מערכת

### עברית
Mini UEBA היא פלטפורמת **User & Entity Behavior Analytics** למעבדה/MVP: היא קולטת אירועי לוג ממקורות שונים, מנרמלת אותם למודל אירוע קנוני אחד, מריצה מנוע חוקי גילוי כדי להפיק התראות מבוססות‑ראיות, ומספקת ממשק חקירה (Investigation) לאנליסטים ולמנהלים.

**מקרי שימוש עיקריים:** קליטת syslog/SNMP/קבצי Windows/webhook; חקירת אירועים והתראות; drill‑down לפי משתמש/מארח/IP; קורלציה של אירועים סביב עוגן; ניהול חוקים, משתמשים והרשאות; דוחות/ייצוא; שימור (retention) וארכוב.

**גבולות המערכת:** מערכת מרובת‑שירותים בקונטיינרים (Docker Compose) לסביבת פיתוח/מעבדה. אין multi‑tenant מלא בפרודקשן, אין HA, ואין רכיבי ענן מנוהלים — אך הגבולות הפנימיים בין השירותים נשמרים בקפדנות.

**סגנון ארכיטקטוני:** פלטפורמה מרובת‑קונטיינרים; frontend הוא BFF (Backend‑for‑Frontend) ללא גישה ישירה למסדי הנתונים; python‑api הוא ה‑API הפנימי הבלעדי מול הנתונים; python‑ingest אחראי לקליטה ולנרמול; detection‑worker רץ ברקע ב‑polling.

**עקרונות תכנון מרכזיים:** (1) **חקירה מבוססת‑ראיות** — כל התראה נשענת על אירועים ממשיים; (2) **דיווח בריאות כן** — סטטוסים לא מנופחים, מצב "משוער/inferred" מסומן במפורש; (3) **בקרת גישה מתוחמת (scoped)** — RBAC/ABAC לפי סוג‑מקור/מארח/CIDR/מחבר, fail‑closed; (4) **קליטה אמיתית** — אין נתוני דמו מזויפים בזרימות ייצור; (5) **בהירות תפעולית** — לוגים, audit ומצבי כשל ברורים.

### English
Mini UEBA is a lab/MVP **User & Entity Behavior Analytics** platform: it ingests log events from several sources, normalizes them into one canonical event model, runs a detection‑rules engine to produce evidence‑based alerts, and provides an investigation UI for analysts and managers.

**Main use‑cases:** ingest syslog / SNMP traps / Windows files / webhooks; investigate events and alerts; drill down by user/host/IP; correlate events around an anchor; manage rules, users and permissions; reports/exports; retention and archive.

**System boundaries:** a containerized multi‑service system (Docker Compose) for dev/lab. No production multi‑tenant HA, no managed cloud services — but the internal service boundaries are enforced strictly.

**Architectural style:** multi‑container platform; the frontend is a **BFF** with no direct DB access; **python‑api** is the sole internal data API; **python‑ingest** owns intake and normalization; **detection‑worker** runs in the background via polling.

**Key design principles:** (1) **evidence‑first investigation** — every alert is backed by real events; (2) **honest health reporting** — statuses are not overstated, "inferred" states are explicitly labeled; (3) **scoped access control** — RBAC/ABAC by source‑type/host/CIDR/connector, fail‑closed; (4) **real ingestion** — no fake/demo data in production flows; (5) **operational clarity** — clear logs, audit, and failure states.

---

## 2. Business & Product Capabilities / יכולות מוצר ועסקיות

### עברית
הטבלה מציגה כל יכולת מוצר ואילו שירותים משתתפים באספקתה.

| יכולת | שירותים משתתפים | סטטוס |
|---|---|---|
| קליטת אירועים (Syslog/SNMP/WEC/Webhook/קובץ) | collectors → python‑ingest | ✅ (WEC seam ✅ / קולט חי 🔒) |
| נרמול למודל קנוני v2 | python‑ingest (parsers) | ✅ |
| גילוי (Detection) | detection‑worker | ✅ |
| התראות (Alerts) | detection‑worker → python‑api → php‑web | ✅ |
| חקירת אירועים | python‑api → php‑web | ✅ |
| Drill‑down ישות/משתמש/מארח | python‑api → php‑web | ✅ |
| קורלציה | python‑api (מנוע חי) → php‑web | ✅ |
| נראות בריאות | python‑ingest/worker (heartbeats) → python‑api → php‑web | ✅ |
| הגדרות חוקים (מבוססות‑סכמה + popup לכל חוק) | python‑api ↔ detection‑worker | ✅ |
| בחירה מרובה + פעולות מרובות (correlate/mute/delete/flag/draft) | php‑web + python‑api | ✅ |
| קידום ידני לאירוע (Incident) | python‑api (flags) → php‑web | ✅ |
| טיוטת הודעה (email/WhatsApp, מודעת‑קורלציה) | python‑api (drafting) → php‑web | ✅ |
| ערכת נושא כהה/בהירה | php‑web | ✅ |
| דוחות/ייצוא CSV | python‑api (reports) → php‑web | ✅ |
| מסירת דוחות ל‑object‑storage | python‑api (delivery) → minio | 🟩 (ידני ✅ / מתוזמן כבוי כברירת‑מחדל) |
| ניהול משתמשים והרשאות | python‑api (accounts) → php‑web | ✅ |
| שימור/ארכוב/מחזור‑חיים | python‑api (retention/archive) → clickhouse/minio/postgres | ✅ |
| מחיקה/השתקה של פריטים (delete/mute) | python‑api (suppressions) → php‑web | ✅ |
| עדכונים חיים (live) לרשימות | php‑web (polling) + python‑api /live/summary | ✅ |

### English
The table lists each product capability and the services that deliver it.

| Capability | Participating services | Status |
|---|---|---|
| Event ingestion (Syslog/SNMP/WEC/Webhook/File) | collectors → python‑ingest | ✅ (WEC seam ✅ / live collector 🔒) |
| Normalization to canonical v2 | python‑ingest (parsers) | ✅ |
| Detection | detection‑worker | ✅ |
| Alerts | detection‑worker → python‑api → php‑web | ✅ |
| Event investigation | python‑api → php‑web | ✅ |
| Entity/user/host drilldown | python‑api → php‑web | ✅ |
| Correlation | python‑api (live engine) → php‑web | ✅ |
| Health visibility | python‑ingest/worker (heartbeats) → python‑api → php‑web | ✅ |
| Rule settings (schema‑driven + per‑rule popup) | python‑api ↔ detection‑worker | ✅ |
| Multi‑select + bulk actions (correlate/mute/delete/flag/draft) | php‑web + python‑api | ✅ |
| Manual incident promotion | python‑api (flags) → php‑web | ✅ |
| Message drafting (email/WhatsApp, correlation‑aware) | python‑api (drafting) → php‑web | ✅ |
| Dark / light theme | php‑web | ✅ |
| Reports / CSV export | python‑api (reports) → php‑web | ✅ |
| Report delivery to object storage | python‑api (delivery) → minio | 🟩 (manual ✅ / scheduled off by default) |
| User & permission management | python‑api (accounts) → php‑web | ✅ |
| Retention / archive / lifecycle | python‑api (retention/archive) → clickhouse/minio/postgres | ✅ |
| Delete / mute of items | python‑api (suppressions) → php‑web | ✅ |
| Live list updates | php‑web (polling) + python‑api /live/summary | ✅ |

---

## 3. Container & Service Catalog / קטלוג קונטיינרים ושירותים

> Compose services (default profile): `postgres`, `clickhouse`, `minio`, `python-api`, `python-ingest`, `detection-worker`, `collector-syslog`, `collector-snmp`, `php-web`. Opt‑in (`--profile wec`): `collector-windows-wec`.

### 3.1 `php-web` — UI + BFF
| Field | Detail (EN) | פרט (HE) |
|---|---|---|
| Purpose | Server‑rendered analyst/admin UI and Backend‑for‑Frontend | ממשק אנליסט/מנהל ו‑BFF |
| Why it exists | Keeps auth/session/RBAC at the edge; no DB driver in the web tier | מרכז אימות/סשן/הרשאות בקצה; אין דרייבר DB בשכבת ה‑web |
| Responsibilities | Login/session, page rendering, proxy file uploads, row actions | התחברות/סשן, רינדור, פרוקסי העלאות, פעולות שורה |
| Enables | All UI capabilities (dashboard, alerts, events, correlation, admin) | כל יכולות ה‑UI |
| Inputs | Browser HTTP (:8080), session cookie | HTTP מהדפדפן, עוגיית סשן |
| Outputs | HTML; JSON for async row/live actions; calls to python‑api/ingest | HTML; JSON; קריאות ל‑python‑api/ingest |
| Interfaces | HTTP; internal token + signed headers `X-Tenant-Id/X-User-Id/X-Role/X-User-Email` | HTTP; טוקן פנימי + כותרות חתומות |
| Dependencies | python‑api, python‑ingest, postgres (declared) | python‑api, python‑ingest |
| Storage | PHP session store; no direct event/DB access in implemented paths | סשן; ללא גישת DB ישירה בזרימות שמומשו |
| Runtime | Apache + php‑fpm | Apache + php‑fpm |
| Health | Implicit (serves pages) | משתמע |
| Classification | **Core** ✅ | ליבה |
| Risks | Dev bootstrap login is enabled by default (`ALLOW_DEV_LOGIN=1`) | התחברות dev פעילה כברירת‑מחדל |
| Ops notes | If pages 502, check python‑api reachability; SSE not used (polling by design) | אם 502 — בדקו זמינות python‑api; אין SSE (polling מכוון) |

### 3.2 `python-api` — Internal Query / Admin API
| Field | Detail (EN) | פרט (HE) |
|---|---|---|
| Purpose | Sole internal API over ClickHouse + control‑plane Postgres | ה‑API הפנימי הבלעדי מול ClickHouse ו‑Postgres |
| Why | Enforces scoping, suppression, auth, audit centrally | אכיפת scoping/השתקה/אימות/audit מרוכזת |
| Responsibilities | Auth, alerts/events/entities/correlation queries, settings, retention+scheduler, archive+delivery, health aggregation, user mgmt | אימות, שאילתות חקירה, הגדרות, retention+scheduler, ארכוב+מסירה, בריאות, ניהול משתמשים |
| Enables | Investigation, RBAC, health, retention, archive, reports, admin | חקירה, הרשאות, בריאות, שימור, ארכוב, דוחות, ניהול |
| Inputs | HTTP from php‑web only (:8001→8000), token‑gated | HTTP מ‑php‑web בלבד, מאחורי טוקן |
| Outputs | JSON; CSV; writes to Postgres/ClickHouse/MinIO | JSON; CSV; כתיבה ל‑Postgres/ClickHouse/MinIO |
| Interfaces | FastAPI/uvicorn; boto3→MinIO; clickhouse‑connect; psycopg | FastAPI; boto3; clickhouse‑connect; psycopg |
| Dependencies | postgres, clickhouse, minio (archive), python‑ingest (/health) | postgres, clickhouse, minio, python‑ingest |
| Storage | Reads/writes both DBs; writes objects to MinIO | קורא/כותב לשני ה‑DB; כותב אובייקטים ל‑MinIO |
| Runtime | Startup migrations; internal retention scheduler thread | מיגרציות בהפעלה; thread מתזמן retention |
| Health | Reports itself "up"; aggregates all component health | מדווח על עצמו; מאחד בריאות רכיבים |
| Classification | **Core** ✅ | ליבה |
| Risks | Suppression uses `NOT IN` id‑sets (fine at MVP scale) | השתקה ב‑NOT IN (סביר לגודל MVP) |
| Ops notes | `GET /api/v1/internal-health`; retention scheduler logs under `api.scheduler` | בדקו internal‑health; לוגי scheduler |

### 3.3 `python-ingest` — Intake & Normalization
| Field | Detail (EN) | פרט (HE) |
|---|---|---|
| Purpose | Receives raw payloads, parses+normalizes to canonical event v2 | קליטת payloads גולמיים ונרמול לאירוע קנוני v2 |
| Why | Centralizes normalization once (collectors stay dumb/light) | ריכוז נרמול פעם אחת (collectors דלים) |
| Responsibilities | Syslog/SNMP/WEC/webhook/upload intake, dedup, dead‑letter, heartbeat sink | קליטה, dedup, dead‑letter, קליטת heartbeats |
| Enables | Ingestion, file import, collector heartbeats | קליטה, ייבוא קבצים, heartbeats |
| Inputs | HTTP (:8002→8000): `/ingest/{syslog,snmp,wec,webhook,upload}`, `/internal/heartbeat` | HTTP: נקודות קליטה + heartbeat |
| Outputs | Rows in ClickHouse (raw/normalized/errors); job rows in Postgres | שורות ב‑ClickHouse; שורות job ב‑Postgres |
| Interfaces | FastAPI; internal token or webhook API‑key | FastAPI; טוקן פנימי או מפתח webhook |
| Dependencies | postgres, clickhouse | postgres, clickhouse |
| Storage | Writes raw_events, normalized_events, ingest_errors; file_import_jobs | כותב raw/normalized/ingest_errors; file_import_jobs |
| Runtime | Startup migrations (adds v2 columns, ingest_errors, service_heartbeats) | מיגרציות בהפעלה |
| Health | `/health`, `/ready` (checks PG+CH) | /health, /ready |
| Classification | **Core** ✅ | ליבה |
| Risks | Webhook dev key seeded only if `SEED_DEV_WEBHOOK_KEY=1` | מפתח webhook נזרע רק בדגל ייעודי |
| Ops notes | Parse failures land in `ingest_errors` (dead‑letter) | כשלי פרסינג נשמרים ב‑ingest_errors |

### 3.4 `detection-worker` — Detection/Correlation Engine (poll‑based)
| Field | Detail (EN) | פרט (HE) |
|---|---|---|
| Purpose | Periodically scans normalized events, persists detections/evidence/edges/rollups | סורק אירועים ומייצר detections/evidence/edges/rollups |
| Why | Poll‑by‑design (no queue/broker in topology) | polling מכוון (אין תור/broker) |
| Responsibilities | Run rule engine per tenant with saved rule configs; write heartbeat each cycle | הרצת מנוע חוקים לפי הגדרות; heartbeat בכל מחזור |
| Enables | Alerts, detection evidence, entity rollups, correlation links | התראות, ראיות, rollups, קישורי קורלציה |
| Inputs | Reads ClickHouse normalized_events; reads rule_configurations (PG) | קורא normalized_events; קורא rule_configurations |
| Outputs | detections, detection_evidence, correlation_edges, top_entities_rollups (CH) | כתיבה ל‑CH |
| Interfaces | No HTTP; background loop (`WORKER_INTERVAL_SECONDS`) | ללא HTTP; לולאת רקע |
| Dependencies | postgres, clickhouse | postgres, clickhouse |
| Storage | ReplacingMergeTree upserts (idempotent, converging) | upserts אידמפוטנטיים |
| Health | Real heartbeat → `service_heartbeats` (service='detection-worker') | heartbeat אמיתי |
| Classification | **Core** ✅ | ליבה |
| Risks | Detections reflect current rule matches within lookback window | detections משקפות התאמות בחלון lookback |
| Ops notes | If alerts stale, check worker logs + heartbeat freshness | אם התראות ישנות — בדקו לוגים ו‑heartbeat |

### 3.5 `postgres` — Control‑Plane Store
| Field | Detail (EN) | פרט (HE) |
|---|---|---|
| Purpose | Authoritative control‑plane / config / audit / job store | מקור אמת לבקרה/קונפיג/audit/jobs |
| Enables | Auth, RBAC, scopes, audit, retention policy/runs, suppressions, heartbeats | אימות, הרשאות, audit, retention, השתקות, heartbeats |
| Storage | See §5 for table catalog | ראו §5 |
| Interfaces | TCP 5432; psycopg pool | TCP 5432 |
| Runtime | `schema.sql` init + startup migrations from both apps | schema.sql + מיגרציות |
| Health | Compose healthcheck (`pg_isready`) | healthcheck |
| Classification | **Core / Stateful** ✅ | ליבה / Stateful |
| Ops notes | Volume `pg_data` — back this up | גבו את pg_data |

### 3.6 `clickhouse` — Event & Detection Analytics Store
| Field | Detail (EN) | פרט (HE) |
|---|---|---|
| Purpose | High‑volume analytical store for events & detections | אחסון אנליטי לנפחים גבוהים |
| Why | Fast "all events for entity in window" queries; TTL lifecycle | שאילתות חלון מהירות; מחזור‑חיים TTL |
| Storage | raw_events, normalized_events, detections, detection_evidence, correlation_edges, rollups, ingest_errors | ראו §5 |
| Interfaces | HTTP 8123 / native 9000; server‑side params | HTTP 8123 / native 9000 |
| Runtime | `schema.sql` + ingest migrations; ReplacingMergeTree + TTL | schema + מיגרציות; TTL |
| Health | Compose healthcheck (`/ping`) | healthcheck |
| Classification | **Core / Stateful** ✅ | ליבה / Stateful |
| Ops notes | Volume `ch_data`; deletes are async `ALTER … DELETE` mutations | גבו ch_data; מחיקות אסינכרוניות |

### 3.7 `minio` — Object Storage (Archive & Delivery)
| Field | Detail (EN) | פרט (HE) |
|---|---|---|
| Purpose | S3‑compatible object store for archived data + delivered reports | אחסון אובייקטים S3‑תואם לארכוב ולדוחות |
| Why | Real archive‑then‑delete + report drops (bucket `ueba-archive`) | ארכוב‑ואז‑מחיקה + הנחת דוחות |
| Enables | Retention archive, report delivery | ארכוב שימור, מסירת דוחות |
| Inputs | S3 API from python‑api (boto3) | S3 API מ‑python‑api |
| Outputs | Objects: `retention/<class>/…jsonl`, `reports/<kind>/…csv` | אובייקטים jsonl/csv |
| Interfaces | S3 (:9002), console (:9003) | S3 / קונסולה |
| Runtime | `ARCHIVE_BACKEND=s3` (active by default) | s3 פעיל כברירת‑מחדל |
| Health | Compose healthcheck (`/minio/health/live`) | healthcheck |
| Classification | **Core (when archive on) / Stateful** ✅ | ליבה בעת ארכוב |
| Ops notes | Volume `minio_data`; if down, archive fails **safe** (retains data) | גבו minio_data; כשל → נתונים נשמרים |

### 3.8 Collectors — `collector-syslog`, `collector-snmp`, `collector-windows-wec`
| Field | syslog | snmp | windows‑wec |
|---|---|---|---|
| Purpose | UDP/TCP syslog listener → HTTP batches | SNMP trap listener (BER decode) → JSON | scaffold for live WEF/WS‑Man reader |
| Interfaces | UDP/TCP 5514 → `/ingest/syslog` | UDP 1620 → `/ingest/snmp` | (none live) → `/ingest/wec` seam |
| SNMP versions | — | v1 ✅, v2c ✅, v3 rejected safely | — |
| Heartbeat | active (up/idle/degraded) | active | scaffold → **idle** (never "up") |
| Classification | **Core** ✅ | **Core** ✅ (v1/v2c) | **Scaffold / 🔒 blocked** (Windows host) |
| Dependency | python‑ingest | python‑ingest | python‑ingest |
| Storage | none (DB‑free) | none | none |
| Ops notes | If idle: no recent events; if down: heartbeat stale | same | opt‑in `--profile wec`; live reader needs Windows/WS‑Man |

*Collectors are deliberately dependency‑light (stdlib + `requests`), hold no DB driver, and forward over HTTP to python‑ingest. / הקולטים דלי‑תלויות, ללא DB, ומעבירים ב‑HTTP ל‑python‑ingest.*

---

## 4. End‑to‑End Architecture Flows / זרימות מקצה‑לקצה

### High‑level container diagram / דיאגרמת קונטיינרים
```mermaid
flowchart TB
  U["Analyst / Admin browser"] -->|HTTP 8080| PHP["php-web (UI + BFF)"]
  PHP -->|internal token + signed headers| API["python-api (query/admin API)"]
  PHP -->|file upload proxy| ING["python-ingest (intake/normalize)"]
  subgraph Collectors
    CS["collector-syslog (UDP/TCP 5514)"]
    CN["collector-snmp (UDP 1620)"]
    CW["collector-windows-wec (scaffold, profile wec)"]
  end
  CS -->|HTTP batches| ING
  CN -->|decoded trap JSON| ING
  CW -. EVTX XML .-> ING
  API --> PG[("postgres control-plane")]
  API --> CH[("clickhouse events/detections")]
  API --> MIN[("minio object archive")]
  ING --> PG
  ING --> CH
  WK["detection-worker (poll)"] --> CH
  WK --> PG
  ING -->|collector heartbeats| PG
  WK -->|worker heartbeat| PG
```

### עברית — תיאור הזרימות
- **התחברות/אימות:** דפדפן → php‑web `/login` → php קורא ל‑python‑api `/auth/login` (PBKDF2). בהצלחה נוצר סשן ונשמרים tenant/user/role/email; כשל → 401 גנרי; חריגת ניסיונות → 429 (נעילה). **כשל:** אם python‑api למטה, נופלים ל‑dev login (אם מאופשר).
- **קליטת אירועים:** מקור → collector → HTTP ל‑python‑ingest → parser → אירוע קנוני → ClickHouse (raw+normalized), כשלים → ingest_errors. **תוצאה גלויה:** האירוע מופיע ב‑Events. **כשל:** flush נכשל → ניסיון חוזר; parse נכשל → dead‑letter.
- **גילוי:** detection‑worker סורק כל X שניות → מנוע חוקים לפי הגדרות tenant → כותב detections/evidence/edges/rollups. **תוצאה:** התראות ב‑Alerts. **כשל:** לולאה לא קורסת; heartbeat מציג מצב.
- **נראות התראות:** php `/alerts` → python‑api → detections **מסוננות scope + לא‑מושתקות** + disposition. **כשל:** אם ה‑worker לא רץ — רשימה ריקה כנה (אין fallback מזויף).
- **דשבורד/שאילתות:** php → python‑api aggregates מסוננים scope + suppression. **כשל:** מצב ריק כן.
- **קורלציה:** אירוע‑עוגן → python‑api מריץ סריקת חלון חיה (scope‑filtered) → timeline + alerts מקושרים.
- **שימור:** scheduler פנימי (24ש') או endpoint ידני → reconcile לפי retention_policies + dead‑letter + jobs; dry‑run כברירת‑מחדל.
- **ארכוב/ייצוא:** מדיניות archive=true → ייצוא JSONL ל‑MinIO → מחיקה (**ארכוב‑ואז‑מחיקה**); כשל ארכוב → **שמירה** (fail‑safe). דוחות: CSV להורדה או מסירה ל‑MinIO.
- **heartbeat/בריאות:** worker כותב heartbeat כל מחזור; collectors שולחים POST `/internal/heartbeat` → python‑ingest upsert ל‑service_heartbeats; python‑api קורא ומדווח.
- **עדכונים חיים:** ה‑UI דוגם `/live/summary`; כשמתגלה שינוי — רענון גוף‑הטבלה במקום (ללא רענון עמוד), עם שימור פילטרים ושורות פתוחות ומחוון live/מתחבר‑מחדש.

### English — flow descriptions
- **Login/auth:** browser → php‑web `/login` → php calls python‑api `/auth/login` (PBKDF2). Success creates a session (tenant/user/role/email); failure → generic 401; too many attempts → 429 lockout. **Failure mode:** if python‑api is down, falls back to dev login (if enabled).
- **Event ingestion:** source → collector → HTTP to python‑ingest → parser → canonical event → ClickHouse (raw+normalized); failures → `ingest_errors`. **Visible outcome:** event appears in Events. **Failure:** flush failure → retry; parse failure → dead‑letter.
- **Detection:** worker scans every N seconds → rule engine with per‑tenant configs → writes detections/evidence/edges/rollups. **Outcome:** alerts appear. **Failure:** loop never crashes; heartbeat reflects state.
- **Alert visibility:** php `/alerts` → python‑api → detections **scope‑filtered + non‑suppressed** + disposition. **Failure:** if worker hasn't run → honest empty list (no fake fallback).
- **Dashboard/query:** php → python‑api aggregates, scope‑ + suppression‑filtered. **Failure:** honest empty state.
- **Correlation:** anchor event → python‑api runs a live windowed scan (scope‑filtered) → timeline + linked alerts.
- **Retention:** internal scheduler (24h) or manual endpoint → reconcile per retention_policies + dead‑letter + jobs; dry‑run by default.
- **Archive/export:** archive=true policy → export JSONL to MinIO → delete (**archive‑then‑delete**); on archive failure → **retain** (fail‑safe). Reports: CSV download or delivery to MinIO.
- **Heartbeat/health:** worker writes a heartbeat each cycle; collectors POST `/internal/heartbeat` → python‑ingest upserts `service_heartbeats`; python‑api reads and reports.
- **Live updates:** the UI polls `/live/summary`; on detected change it refreshes the table body in place (no full reload), preserving filters and expanded rows, with a live/reconnecting indicator.

### Ingestion data flow / זרימת נתוני קליטה
```mermaid
flowchart LR
  SRC["Log source"] --> COL["Collector"]
  COL -->|HTTP| ING["python-ingest"]
  ING -->|parse + normalize| NRM["Canonical event v2"]
  NRM --> RAW[("raw_events")]
  NRM --> NE[("normalized_events")]
  NRM -->|parse failures| DL[("ingest_errors (dead-letter)")]
  NE --> WK["detection-worker (poll)"]
  WK --> DET[("detections")]
  WK --> EV[("detection_evidence")]
  WK --> ED[("correlation_edges")]
  WK --> RO[("top_entities_rollups")]
```

### Request / query flow / זרימת בקשה ושאילתה
```mermaid
sequenceDiagram
  participant B as Browser
  participant P as php-web (BFF)
  participant A as python-api
  participant C as ClickHouse
  participant G as Postgres
  B->>P: GET /alerts (session cookie)
  P->>A: GET /api/v1/alerts (token + X-User-Id/Role/Email)
  A->>A: load_effective_scopes(user)
  A->>C: detections FINAL WHERE tenant + scope + not-suppressed
  A->>G: alert_dispositions + item_suppressions
  A-->>P: scoped alerts JSON
  P-->>B: server-rendered rows
```

---

## 5. Data Layer / שכבת הנתונים

### עברית
**Postgres — בקרה/קונפיג/audit (נשמר לרוב ללא הגבלה):**
- זהות/הרשאות: `tenants, users, roles, permissions, role_permissions, api_keys, user_scopes`.
- מקורות/מחברים: `source_systems, parser_profiles, connector_credentials, source_health`.
- חוקים: `rule_definitions, rule_configurations` (כולל עמודת `params` JSONB — הגדרות גילוי מבוססות‑סכמה).
- חקירה/תיוק: `alert_dispositions, event_flags` (דגלי "incident" — קידום ידני של אירוע), `item_suppressions` (מחיקה‑רכה/השתקה), `cases, case_alerts, case_notes, saved_searches, user_preferences, dashboard_presets` (חלקם תשתית לא‑מלאה ב‑UI).
- תפעול/הקשחה (מיגרציות): `audit_log, retention_policies, retention_runs, report_deliveries, login_throttle, service_heartbeats, webhook_delivery_dedup, report_definitions, report_runs, file_import_jobs`.

**ClickHouse — נתוני אירועים/גילוי (מחזור‑חיים ב‑TTL):**
- `raw_events` (payload גולמי), `normalized_events` (אירוע קנוני v2), `detections` + `detection_evidence` (+ `detection_evidence_by_event`), `correlation_edges`, `top_entities_rollups` + rollups שעתי/יומי, `source_ingest_metrics`, `ingest_errors` (dead‑letter, TTL 90 יום). טבלאות מרכזיות הן ReplacingMergeTree (upsert אידמפוטנטי).

**Object storage (MinIO):** bucket `ueba-archive` — ארכוב שימור כ‑JSONL תחת `retention/<class>/…`, ודוחות שנמסרו כ‑CSV תחת `reports/<kind>/…`.

**מדוע כל טכנולוגיה:** Postgres לעקביות/עסקאות בקרה; ClickHouse לנפחי אירועים ושאילתות אנליטיות; MinIO לאובייקטים ארוכי‑טווח מחוץ ל‑DB התפעולי.

### English
**Postgres — control‑plane/config/audit (mostly kept indefinitely):**
- Identity/RBAC: `tenants, users, roles, permissions, role_permissions, api_keys, user_scopes`.
- Sources/connectors: `source_systems, parser_profiles, connector_credentials, source_health`.
- Rules: `rule_definitions, rule_configurations` (incl. a `params` JSONB column — schema‑driven detection settings, e.g. A2 off‑hours, P1 escalation window).
- Investigation/casework: `alert_dispositions, event_flags` (manual "incident" promotion), `item_suppressions` (soft‑delete / mute), `cases, case_alerts, case_notes, saved_searches, user_preferences, dashboard_presets` (some are groundwork not fully surfaced in the UI).
- Operational/hardening (migrations): `audit_log, retention_policies, retention_runs, report_deliveries, login_throttle, service_heartbeats, webhook_delivery_dedup, report_definitions, report_runs, file_import_jobs`.

**ClickHouse — event/detection data (TTL lifecycle):**
- `raw_events` (raw payload), `normalized_events` (canonical v2), `detections` + `detection_evidence` (+ `detection_evidence_by_event`), `correlation_edges`, `top_entities_rollups` + hourly/daily rollups, `source_ingest_metrics`, `ingest_errors` (dead‑letter, 90‑day TTL). Core tables are ReplacingMergeTree (idempotent upsert).

**Object storage (MinIO):** bucket `ueba-archive` — retention archives as JSONL under `retention/<class>/…`, delivered reports as CSV under `reports/<kind>/…`.

**Why each technology:** Postgres for control‑plane consistency/transactions; ClickHouse for event‑scale analytics; MinIO for long‑lived objects outside the operational DBs.

| Data class | Store | Lifecycle |
|---|---|---|
| Raw payloads | ClickHouse `raw_events` | TTL (schema default) |
| Normalized events | ClickHouse `normalized_events` | TTL + per‑policy retention |
| Detections/evidence | ClickHouse | TTL + worker re‑derivation |
| Dead‑letter | ClickHouse `ingest_errors` | 90‑day TTL + prune |
| Control‑plane/config | Postgres | kept indefinitely |
| Audit | Postgres `audit_log` | kept indefinitely |
| Archived data / reports | MinIO | manual/lifecycle (no auto‑expiry yet) |

---

## 6. Security & Access Model / אבטחה ומודל גישה

### עברית
- **אימות:** סיסמאות ב‑PBKDF2‑HMAC‑SHA256 (`users.password_hash`); php‑web מאמת מול python‑api (`/auth/login`) — שומר גבול BFF. קיימת התחברות‑dev מגודרת (`ALLOW_DEV_LOGIN`).
- **הרשאות:** RBAC לפי תפקיד (admin/analyst/viewer) + ABAC לפי `user_scopes` (source_type/host/cidr/connector), סמנטיקת OR, **ללא scope = בלתי‑מוגבל**, admin עוקף. אכיפה על שורות **וגם** על אגרגטים; scope שלא ניתן לבטא על טבלת detections **נכשל‑סגור (fail‑closed)**.
- **admin מול מוגבל:** admin רואה הכול (כולל בריאות מקורות); משתמש מוגבל רואה רק בתחום שלו, ולא רואה בריאות מקורות (§7/§6 החלטה).
- **audit:** פעולות ניהול/השתקה/שימור/מסירה/כניסה נכתבות ל‑`audit_log` עם `actor_user_id` (וכן `actor_email`). admin אמיתי מתועד ב‑id; ה‑dev‑admin מתועד ב‑email בלבד (כן ומתוחם).
- **משתמשים מושבתים/נעילה/איפוס סיסמה:** התחברות של חשבון מושבת מוחזרת כ‑401 גנרי (אנטי‑הצפה); נעילת‑כשלים בחלון גולש → 429; שחזור admin דרך `/admin/users/{id}/unlock`; איפוס סיסמה דרך endpoint ניהול.
- **מגבלות ידועות:** נעילה לפי email בלבד (לא לפי IP); ה‑dev‑admin עוקף נעילה; ערוץ‑צד תזמוני קטן במסלול המושבת.

### English
- **Authentication:** PBKDF2‑HMAC‑SHA256 password hashes (`users.password_hash`); php‑web authenticates via python‑api (`/auth/login`), preserving the BFF boundary. A gated dev login exists (`ALLOW_DEV_LOGIN`).
- **Authorization:** RBAC by role (admin/analyst/viewer) + ABAC via `user_scopes` (source_type/host/cidr/connector), OR semantics, **no‑scope = unrestricted**, admin bypass. Enforced on rows **and** aggregates; a scope that can't be expressed on the detections table **fails closed**.
- **Admin vs restricted:** admin sees everything (including source health); a restricted user sees only in‑scope data and does not see source health (§6/§7 decision).
- **Audit:** admin/suppression/retention/delivery/login actions write to `audit_log` with `actor_user_id` (and `actor_email`). A real admin is recorded by id; the dev‑admin is recorded by email only (honest, bounded).
- **Disabled users / lockout / password reset:** a disabled‑account login returns a generic 401 (anti‑enumeration); a sliding‑window failed‑login lockout returns 429; admin recovery via `/admin/users/{id}/unlock`; password reset via an admin endpoint.
- **Known limitations:** lockout is per‑email (not per‑IP); the dev‑admin bypasses lockout; a minor timing side‑channel remains on the disabled path.

---

## 7. Health, Observability & Operational Truthfulness / בריאות, נראות וכנות תפעולית

### עברית
`python-api /internal-health` מאחד את מצב הרכיבים. **מדידה:**
- **בדיקה אמיתית:** Postgres/ClickHouse (query), python‑api (עצמו), python‑ingest (`/health`).
- **heartbeat אמיתי:** detection‑worker וה‑collectors כותבים ל‑`service_heartbeats`.
- **משוער (inferred):** רק כאשר אין heartbeat — נגזר מפעילות אירועים ומסומן במפורש (לעולם לא "up" מזויף).

**משמעות סטטוסים:** `up` = מאושר (בדיקה/heartbeat טרי); `idle` = heartbeat טרי אך ללא פעילות/scaffold; `degraded` = ה‑heartbeat מדווח כשלי‑העברה; `down` = heartbeat ישן/מת; `unknown` = אין אות; `inferred` = נגזר מפעילות בלבד (fallback מתויג). ה‑scheduler ל‑retention נחשף כרכיב "retention scheduler" (מצב ריצה אחרונה). collector‑windows‑wec מדווח **idle/scaffold** ולעולם לא "up".

### English
`python-api /internal-health` aggregates component state. **Measurement:**
- **Real probe:** Postgres/ClickHouse (query), python‑api (self), python‑ingest (`/health`).
- **Real heartbeat:** detection‑worker and collectors write to `service_heartbeats`.
- **Inferred:** only when no heartbeat exists — derived from event activity and explicitly labeled (never a fake "up").

**Status meanings:** `up` = confirmed (probe/fresh heartbeat); `idle` = fresh heartbeat but no activity/scaffold; `degraded` = heartbeat reports forwarding failures; `down` = stale/dead heartbeat; `unknown` = no signal; `inferred` = derived from activity only (labeled fallback). The retention scheduler surfaces as a "retention scheduler" component (last‑run state). `collector-windows-wec` reports **idle/scaffold** and never "up".

### Health / heartbeat visibility / נראות בריאות
```mermaid
flowchart TB
  WK["detection-worker"] -->|upsert each cycle| HB[("service_heartbeats")]
  CS["collector-syslog"] -->|POST /internal/heartbeat| ING["python-ingest"]
  CN["collector-snmp"] --> ING
  CW["collector-windows-wec (scaffold)"] --> ING
  ING -->|upsert| HB
  API["python-api /internal-health"] -->|read last_beat| HB
  API -->|probe| PG[("postgres")]
  API -->|probe| CH[("clickhouse")]
  API -->|probe /health| INGH["python-ingest"]
  API --> STATUS{"up / idle / degraded / down / unknown / inferred"}
```

---

## 8. Current Maturity & Known Gaps / בשלות ופערים ידועים

| Area / תחום | Status | Notes / הערות |
|---|---|---|
| Syslog ingestion | ✅ Verified | collector → ingest → normalize, runtime‑validated |
| SNMP v2c ingestion | ✅ Verified | crafted trap → normalized event |
| SNMP v1 ingestion | ✅ Verified | v1 Trap‑PDU decoded end‑to‑end |
| SNMP v3 | 🟩 Safe reject | requires USM auth/priv — rejected with clear error |
| Windows WEC ingest **seam** | ✅ Verified | `/ingest/wec` EVTX XML → `windows_wec` events |
| Windows WEC **live collector** | 🔒 Blocked | needs Windows WS‑Man/WEF host; scaffold reports idle |
| File upload import | 🟩 Implemented | day‑one workflow |
| Webhook ingestion | 🟩 Implemented | API‑key gated; dev key opt‑in |
| Detection engine | ✅ Verified | per‑tenant rule configs applied by worker |
| Correlation | ✅ Verified | live windowed scan, scope‑filtered |
| Alerts (persisted‑only, scoped) | ✅ Verified | no live‑compute fallback; honest empty |
| Scoping on rows + aggregates | ✅ Verified | fail‑closed; no cross‑scope leakage |
| Delete / mute (suppressions) | ✅ Verified | soft‑delete (admin) + mute (analyst), audited |
| Multi‑select + bulk actions | ✅ Verified | bulk correlate / mute / delete / flag / draft; selection survives live refresh |
| Manual incident flag | ✅ Verified | reversible event status (`event_flags`), list+detail badge, audited |
| Live updates | ✅ Verified | in‑place table refresh; single channel; live/reconnecting/paused |
| Quick message drafting | ✅ Verified | scope‑applied, correlation‑aware email + WhatsApp drafts (copy‑only) |
| Theme system (dark / light) | ✅ Verified | token‑override, FOUC‑free, persisted; semantics stable |
| Detection settings — schema‑driven | ✅ Verified | `params` JSONB + `SETTINGS_SCHEMA`; per‑rule popup; worker applies via `RuleConfig.extra` |
| Rule‑specific settings (A2 off‑hours, P1 window) | ✅ Verified | edited in the per‑rule popup, consumed by the engine |
| Retention (dry‑run + apply) | ✅ Verified | idempotent, audited |
| Retention scheduler | ✅ Verified | internal, advisory‑lock, records runs |
| Archive to object storage | ✅ Verified | S3/MinIO archive‑then‑delete, fail‑safe |
| Report CSV export/download | ✅ Verified | scope‑applied |
| Report delivery (manual) | ✅ Verified | drop CSV to MinIO, audited |
| Report delivery (scheduled) | 🟨 Implemented, off | `REPORT_DELIVERY_ENABLED=0` by default; loop present |
| Collector heartbeats | ✅ Verified | up/idle/degraded/down transitions |
| Health honesty (inferred labeling) | ✅ Verified | no fake "up" |
| Auth + disabled + password reset | ✅ Verified | PBKDF2, admin flows |
| Failed‑login lockout | ✅ Verified | sliding window, anti‑enumeration, admin unlock |
| Source‑health scoping | ✅ Verified | admin/unrestricted‑only |
| Admin actor identity | ✅ Verified | real `actor_user_id` + `actor_email` |
| Rule settings write path | ✅ Verified | worker applies saved configs |
| Redis / queue | ⚪ Removed | poll‑based by design (no broker) |
| Per‑IP login throttle | ⚪ Deferred | per‑email only today |
| Cases / saved searches UI | 🟨 Groundwork | tables exist; not fully surfaced in UI |

---

## 9. Deployment & Runtime Topology / פריסה וטופולוגיה

### עברית
- **פריסה משותפת:** כל השירותים עולים יחד ב‑`docker compose up -d`. `collector-windows-wec` הוא opt‑in (`--profile wec`).
- **למה Compose:** סביבת פיתוח/מעבדה בהרצה אחת; אין תלות ב‑orchestrator כבד.
- **יחסי הפעלה:** python‑api/ingest/worker/collectors תלויים ב‑postgres+clickhouse בריאים (`depends_on: condition: service_healthy`). php‑web תלוי ב‑postgres/python‑api/python‑ingest.
- **Volumes מתמידים:** `pg_data, ch_data, minio_data, archive_data` — אלה מה שיש לגבות.
- **רשת פנימית:** רשת `ueba_default`; python‑api אינו ציבורי — רק php‑web מגיע אליו עם טוקן.
- **מה יכול ליפול עצמאית:** collector בודד, worker, minio (ארכוב נכשל‑בטוח), php‑web — בלי להפיל את שאר המערכת. postgres/clickhouse הם קריטיים.
- **Stateful מול Stateless:** Stateful = postgres, clickhouse, minio. Stateless = php‑web, python‑api, python‑ingest, detection‑worker, collectors.

### English
- **Deployed together:** all services come up with `docker compose up -d`. `collector-windows-wec` is opt‑in (`--profile wec`).
- **Why Compose:** single‑command dev/lab environment; no heavy orchestrator dependency.
- **Startup relationships:** python‑api/ingest/worker/collectors depend on healthy postgres+clickhouse (`depends_on: service_healthy`). php‑web depends on postgres/python‑api/python‑ingest.
- **Persistent volumes:** `pg_data, ch_data, minio_data, archive_data` — these are what to back up.
- **Internal network:** `ueba_default`; python‑api is not public — only php‑web reaches it with a token.
- **Independent failure:** a single collector, the worker, MinIO (archive fails safe), or php‑web can fail without taking down the rest. postgres/clickhouse are critical.
- **Stateful vs stateless:** Stateful = postgres, clickhouse, minio. Stateless = php‑web, python‑api, python‑ingest, detection‑worker, collectors.

| Service | Port(s) | Stateful? | Back up? |
|---|---|---|---|
| postgres | 5432 | Yes | Yes (`pg_data`) |
| clickhouse | 8123 / 9000 | Yes | Yes (`ch_data`) |
| minio | 9002 / 9003 | Yes | Yes (`minio_data`) + `archive_data` |
| python-api | 8001→8000 | No | No |
| python-ingest | 8002→8000 | No | No |
| detection-worker | — | No | No |
| collector-syslog | 5514 udp/tcp | No | No |
| collector-snmp | 1620 udp | No | No |
| php-web | 8080→80 | No (session only) | No |

---

## 10. Feature‑to‑Component Mapping / מיפוי יכולת→רכיב

| Feature / יכולת | php-web | python-api | python-ingest | detection-worker | collectors | postgres | clickhouse | minio |
|---|:--:|:--:|:--:|:--:|:--:|:--:|:--:|:--:|
| Login / auth | ● | ● | | | | ● | | |
| Alerts | ● | ● | | ● | | ● | ● | |
| Event search | ● | ● | | | | | ● | |
| Entity drilldown | ● | ● | | | | | ● | |
| Correlation | ● | ● | | | | | ● | |
| Rule settings | ● | ● | | ● (applies) | | ● | | |
| File import | ● | | ● | | | ● | ● | |
| Syslog ingestion | | | ● | | ● | | ● | |
| SNMP ingestion (v1/v2c) | | | ● | | ● | | ● | |
| WEC ingestion (seam) | | | ● | | (scaffold) | | ● | |
| Delete / mute | ● | ● | | | | ● | ● | |
| Multi‑select + bulk actions | ● | ● | | | | ● | ● | |
| Manual incident flag | ● | ● | | | | ● | ● | |
| Quick message drafting | ● | ● | | | | | ● | |
| Theme (dark/light) | ● | | | | | | | |
| Detection settings (schema‑driven) | ● | ● | | ● (applies) | | ● | | |
| Live updates | ● | ● | | | | | ● | |
| Health dashboard | ● | ● | ● (heartbeat sink) | ● (heartbeat) | ● (heartbeat) | ● | | |
| Retention | ● | ● | | | | ● | ● | ● |
| Archive | | ● | | | | ● | ● | ● |
| Reports / export | ● | ● | | | | | ● | ● |
| Audit logging | | ● | ● | | | ● | | |
| User management | ● | ● | | | | ● | | |

---

## 11. Operator Notes / הערות למפעיל

### עברית
- **התראות לא מופיעות:** ודאו ש‑detection‑worker רץ ו‑heartbeat טרי (`/internal-health`); בדקו שיש `normalized_events`; זכרו שאין fallback מזויף — רשימה ריקה = ה‑worker לא הפיק detections או שהכול מחוץ ל‑scope/מושתק.
- **collector idle/down:** `idle` = אין אירועים אחרונים; `down` = heartbeat ישן (בדקו שהתהליך חי ושה‑ingest זמין); windows‑wec תמיד idle (scaffold).
- **ה‑UI ללא נתונים:** בדקו זמינות python‑api (php יראה שגיאה); בדקו scope של המשתמש; בדקו ClickHouse בריא.
- **detections מפסיקות להתעדכן:** לוגי detection‑worker + טריות heartbeat; ודאו שהגדרות החוקים תקינות (`/settings/rules`).
- **retention/archive נכשל:** בדקו `retention_runs` ורכיב "retention scheduler" ב‑health; לארכוב — ודאו ש‑MinIO בריא; כשל ארכוב **שומר** נתונים (fail‑safe) ומתועד.
- **לוגים רלוונטיים:** `docker compose logs python-api|python-ingest|detection-worker|collector-*`; audit ב‑Postgres `audit_log`; dead‑letter ב‑ClickHouse `ingest_errors`.

### English
- **Alerts not appearing:** confirm detection‑worker is running with a fresh heartbeat (`/internal-health`); confirm `normalized_events` exist; remember there is no fake fallback — an empty list means the worker produced no detections or everything is out of scope/suppressed.
- **Collector idle/down:** `idle` = no recent events; `down` = stale heartbeat (check the process is alive and ingest is reachable); windows‑wec is always idle (scaffold).
- **UI shows no data:** check python‑api reachability (php surfaces an error); check the user's scope; check ClickHouse health.
- **Detections stop updating:** detection‑worker logs + heartbeat freshness; verify rule settings (`/settings/rules`).
- **Retention/archive fails:** check `retention_runs` and the "retention scheduler" health component; for archive, confirm MinIO is healthy; an archive failure **retains** data (fail‑safe) and is recorded.
- **Most relevant logs:** `docker compose logs python-api|python-ingest|detection-worker|collector-*`; audit in Postgres `audit_log`; dead‑letter in ClickHouse `ingest_errors`.

---

## 12. Investigation & Admin Actions — Endpoints / פעולות חקירה וניהול — נקודות קצה

### עברית
נקודות קצה שנוספו לזרימות ה‑UI האחרונות (כולן דרך python‑api, מאחורי הטוקן הפנימי; php‑web מפרוקסי):

- **מחיקה/השתקה (delete/mute):** `POST /alerts|events/{id}/suppress`, `POST …/restore`; מרובה: `POST /bulk/suppress`, `POST /bulk/restore`. מחיקה = admin בלבד; השתקה = אנליסט; שתיהן מתועדות. סמנטיקה נפרדת: מחיקה מסתירה מכל תצוגה, השתקה מסתירה מברירת‑מחדל וניתנת לביטול.
- **קידום אירוע (Incident):** `POST /events/{uid}/flag`, `POST /events/{uid}/unflag`, `POST /events/bulk-flag`; מסנן `/events?flagged=true`. דגל הפיך על אירוע, מתויג בתצוגה, מתועד.
- **טיוטת הודעה:** `POST /draft` — סיכום מודע‑קורלציה (email + WhatsApp), מסונן‑scope, להעתקה בלבד (ללא שליחה).
- **הגדרות גילוי:** `GET /settings/rules` מחזיר `schema` + `param_schema` לכל חוק; `PUT /settings/rules` מקבל `params`. php: `POST /settings/rule` (שמירת חוק בודד מה‑popup). הגדרות ספציפיות‑לחוק (A2 שעות off‑hours, P1 חלון הסלמה) נצרכות ע"י ה‑worker דרך `RuleConfig.extra`.
- **ניהול משתמשים:** `POST /accounts/{id}/unlock` (שחרור נעילת‑התחברות) בנוסף ל‑create/edit/scopes/password.

**UI:** בחירה מרובה + סרגל פעולות מרובות; עדכונים חיים במקום (ערוץ יחיד, live/reconnecting/paused); ערכת נושא כהה/בהירה (נשמרת); מיקרו‑אנימציות עם כיבוד `prefers-reduced-motion`.

### English
Endpoints added for the recent UI flows (all via python‑api behind the internal token; php‑web proxies):

- **Delete / mute:** `POST /alerts|events/{id}/suppress`, `POST …/restore`; bulk: `POST /bulk/suppress`, `POST /bulk/restore`. Delete = admin only; mute = analyst; both audited. Distinct semantics: delete hides from all views, mute hides from default views and is reversible.
- **Incident promotion:** `POST /events/{uid}/flag`, `POST /events/{uid}/unflag`, `POST /events/bulk-flag`; filter `/events?flagged=true`. A reversible per‑event status, badged in list + detail, audited.
- **Quick message drafting:** `POST /draft` — scope‑applied, correlation‑aware email + WhatsApp drafts; copy‑only (no send).
- **Detection settings:** `GET /settings/rules` returns `schema` + per‑rule `param_schema`; `PUT /settings/rules` accepts `params`. php: `POST /settings/rule` (single‑rule save from the popup). Rule‑specific settings (A2 off‑hours window, P1 escalation window) are consumed by the worker via `RuleConfig.extra`.
- **User management:** `POST /accounts/{id}/unlock` (clear a failed‑login lockout) plus create/edit/scopes/password.

**UI:** multi‑select + bulk action bar; in‑place live updates (single channel; live/reconnecting/paused); dark/light theme (persisted); micro‑interactions that respect `prefers-reduced-motion`.

---

## 13. Executive Summary / תקציר מנהלים

### עברית
Mini UEBA מספקת צינור UEBA שלם ומאומת מקצה‑לקצה בקונטיינרים: קליטה אמיתית (syslog, SNMP v1/v2c, ייבוא קבצים, webhook, ו‑seam ל‑WEC), נרמול קנוני, גילוי מבוסס‑חוקים, חקירה מבוססת‑ראיות, קורלציה, ובקרת גישה מתוחמת (fail‑closed) על שורות ואגרגטים כאחד. הבשלות התפעולית גבוהה: heartbeats אמיתיים ובריאות כנה (ללא "up" מזויף), שימור עם scheduler פנימי, **ארכוב אמיתי ל‑object‑storage בשיטת ארכוב‑ואז‑מחיקה עם fail‑safe**, מחיקה/השתקה מבוקרות ומתועדות, עדכונים חיים ב‑UI, והגנת התחברות מפני ניסיונות כושלים ללא הצפת‑משתמשים.

חוויית האנליסט הורחבה: **בחירה מרובה + פעולות מרובות** (קורלציה/מחיקה/השתקה/דגל/טיוטה), **קידום ידני לאירוע (Incident)**, **טיוטת הודעה מודעת‑קורלציה** (email/WhatsApp), **ערכת נושא כהה/בהירה**, ו‑**הגדרות גילוי מבוססות‑סכמה** עם popup לכל חוק (למשל בחירת שעות ה‑off‑hours ל‑A2 וחלון ההסלמה ל‑P1) שה‑worker אוכף.

**חוזקות ארכיטקטוניות:** גבולות שירות נקיים (BFF, API פנימי בלעדי, קליטה נפרדת), אחסון מתאים‑לתפקיד (Postgres בקרה / ClickHouse אירועים / MinIO אובייקטים), וכנות תפעולית עקבית.

**מגבלות עיקריות:** קולט WEC חי חסום (דורש מארח Windows); SNMPv3 נדחה בבטחה במקום להיתמך; מסירת דוחות מתוזמנת מוטמעת אך כבויה כברירת‑מחדל; נעילת‑התחברות לפי email בלבד; חלק מטבלאות ה‑casework הן תשתית שאינה חשופה ב‑UI.

**לשיפור הבא:** מארח מעבדה ל‑WEC; throttle לפי IP; מחזור‑חיים לאובייקטים בארכיב; חשיפת casework ב‑UI.

### English
Mini UEBA delivers a complete, end‑to‑end‑validated UEBA pipeline in containers: real ingestion (syslog, SNMP v1/v2c, file import, webhook, and a WEC seam), canonical normalization, rules‑based detection, evidence‑first investigation, correlation, and fail‑closed scoped access control on both rows and aggregates. Operational maturity is high: real heartbeats and honest health (no fake "up"), retention with an internal scheduler, **real object‑storage archive using archive‑then‑delete with fail‑safe**, audited delete/mute, live UI updates, and failed‑login protection without user enumeration.

The analyst experience is broadened: **multi‑select + bulk actions** (correlate/delete/mute/flag/draft), **manual incident promotion**, **correlation‑aware message drafting** (email/WhatsApp), a **dark/light theme**, and **schema‑driven detection settings** with a per‑rule popup (e.g. choosing A2's off‑hours window and P1's escalation window) that the worker enforces.

**Architectural strengths:** clean service boundaries (BFF, a single internal API, separate intake), fit‑for‑purpose storage (Postgres control‑plane / ClickHouse events / MinIO objects), and consistent operational truthfulness.

**Main limitations:** the live WEC collector is blocked (needs a Windows host); SNMPv3 is safely rejected rather than supported; scheduled report delivery is implemented but off by default; login lockout is per‑email only; some casework tables are groundwork not surfaced in the UI.

**Improve next:** a WEC lab host; per‑IP throttling; lifecycle for archived objects; surfacing casework in the UI.
