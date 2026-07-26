# Production Readiness

Hardening the Mini UEBA platform for production. Practical over exhaustive —
every item is grounded in what's actually built (see `architecture.md`,
`docs/database-design.md`, `docs/ingestion-mvp.md`, `docs/detection-correlation.md`,
`docs/php-ui.md`). The migration path from the standalone tool is in
`docs/migration-plan.md`.

Guiding constraint: **none of this may slow down or complicate investigation.**
Correlation stays one click; alerts stay evidence-first; the dashboard stays
purposeful. Hardening lives in the plumbing, not the analyst's face.

---

## 1. Production Readiness Checklist

**Must-have before first production tenant**
- [ ] Real auth provider (Postgres `users` + `password_verify`) replacing the dev login; session cookies `Secure`+`HttpOnly`+`SameSite=Lax`.
- [ ] `INTERNAL_API_TOKEN` and all secrets sourced from a secret manager, not env defaults; TLS between php-web ↔ python-api/ingest (or a trusted private network).
- [ ] python-api / python-ingest not internet-exposed (only php-web and the webhook endpoint are public; webhook is API-key gated + rate-limited).
- [ ] Tenant scoping asserted in every ClickHouse query and Postgres query (add a lint/test that greps for `tenant_id` in query builders).
- [ ] Ingestion never loses data: dead-letter (`ingest_errors`) wired for all sources; import jobs end in a terminal state.
- [ ] ClickHouse batched inserts (async or app-batched); TTLs applied; backups/replication for Postgres (control plane) configured.
- [ ] Health checks (`/health`, `/ready`) wired to the orchestrator; source-health job running.
- [ ] Audit logging on admin actions (`audit_log`) enabled.
- [ ] Structured logs + core metrics (ingest lag, parser failures, queue depth) shipping to a collector.
- [ ] Load test at expected EPS; verify dashboard/correlation p95 latency.

**Should-have (early post-MVP)**
- [ ] Per-tenant rate limits and resource quotas; per-tenant retention overrides.
- [ ] Materialized `detections` table + worker (replace live-compute for large tenants).
- [ ] Redis cache for dashboard summary + entity profiles.
- [ ] Alerting on the platform's own SLOs (ingest lag, queue depth, source down).

---

## 2. Security Model

**Authentication.** End-user auth lives entirely in php-web (session cookie).
Replace `Auth::attempt()`'s dev provider with a Postgres `users` lookup using
`password_verify` over a strong hash (argon2id/bcrypt). Support SSO/OIDC later by
swapping the provider — the session shape is unchanged.

**Service-to-service.** php-web → python-api/ingest over the internal network with
a shared `INTERNAL_API_TOKEN` bearer plus signed context headers
(`X-Tenant-Id/X-User-Id/X-Role`). python-api trusts those headers only when the
token validates and is **never** publicly reachable. This is the BFF boundary
(architecture §7): one public entrypoint, one trusted internal API.

**RBAC.** Roles → permission bundles (`roles`/`role_permissions`/`permissions`).
Enforced in two places: php-web routes (admin-gated operational pages) and
python-api (`require_admin`). Analyst = investigate + dispose; admin = connectors,
rules, users, retention.

**Tenant isolation.** `tenant_id` is on every Postgres row and every ClickHouse
row, is set from the authenticated session (never from client input), and is a
mandatory predicate in every query. ClickHouse `ORDER BY` keys lead with
`tenant_id` so scoping is also an index prefix. Recommended guardrail: a test that
fails if any query builder omits a `tenant_id` bind.

**API keys.** `api_keys` stores only a prefix + hash; the raw key is shown once at
creation. Keys carry scopes (e.g. `ingest:webhook`), optional expiry, and a
revocation timestamp. Webhook auth looks up by prefix and compares the hash.

**Secret management.** `connector_credentials` stores **references only**
(`secret_ref`, e.g. `vault://…`) plus non-secret metadata (rotation/expiry) — raw
secrets never touch the database. The prohibition on Claude/UI ever handling raw
secrets is structural: the UI collects a reference, the worker resolves it from
the vault at use time.

**Audit logging.** `audit_log` (003_hardening.sql) records connector edits, rule
changes, alert dispositions, API-key lifecycle, and logins with actor, target,
detail, IP, timestamp. Append-only by convention; surfaced to admins later.

---

## 3. Reliability & Retry Design

**Intake split (already built).** File upload + webhook are synchronous (the
caller is waiting — matches the current tool's "upload and see results"); syslog/
SNMP/WEC are push-based and go through collectors → queue first, so a slow parser
never blocks a device.

**Batching.** Collectors already batch (`BatchForwarder`: flush on size or timer)
and the ClickHouse writer inserts in batches. Recommendation: standardize on
app-side batches of 1–5k rows (`INGEST_MAX_BATCH_ROWS`) or ClickHouse async
inserts; never insert per-event.

**Retries.** Collector→ingest forwarding already retries the whole batch on the
next tick instead of dropping (at-least-once). For ingest→ClickHouse, wrap inserts
in bounded exponential-backoff retry; on final failure, the batch goes to the
dead-letter path (§4), never silently dropped. Retries must be **idempotent-safe**:
`event_uid` is unique per normalized row and within-batch dedup uses `dedup_hash`,
so a retried batch doesn't corrupt investigations (cross-import recurrence is never
suppressed — it's signal).

**Backpressure.** The queue is the shock absorber for bursts. Add: bounded queue
length with collector-side slow-down (or spill-to-disk) when depth exceeds a
threshold; webhook returns `429` when a tenant exceeds its rate limit
(`rate_limit_per_min` + `webhook_delivery_dedup` for replay safety). Workers scale
horizontally off the queue.

**Partial-failure visibility.** `file_import_jobs` has explicit states
(pending → processing → completed | **partial** | failed) with ok/failed/deduped
counts and an error message — a partial import is visibly partial, not a silent
success. The Imports page surfaces this directly.

**Source-outage visibility.** `source_health` + the health classifier
(healthy/noisy/degraded/**down**/unknown) make a silent live source show as
**down** after >60m with no events. Surfaced on the dashboard roll-up and the
Source Health page.

---

## 4. Dead-Letter / Error-Handling Design

**Principle: no silent event loss.** Every input record yields an event **or** a
dead-letter row; the counts must reconcile.

- **Parse failures** → `ingest_errors` (ClickHouse, 90-day TTL) with reason,
  raw fragment, parser, source, and lineage (import_job_id/connector_id). The raw
  payload is also retained in `raw_events`, so a record can be re-parsed after a
  parser fix.
- **Write failures** (ClickHouse unavailable) → retry with backoff; on exhaustion,
  the raw batch is preserved (queue redelivery for streamed sources; the retained
  file for imports) and the job/connector is marked failed/degraded.
- **Reprocessing** → a failed/partial import retains its `raw_id`; a reprocess job
  re-runs normalization from stored raw without the original upload. `event_uid`
  regeneration + `dedup_hash` keep a reprocess from double-counting.
- **Visibility** → dead-letter volume is a first-class metric (parser-failure rate
  feeds the `degraded` health status) and should be a dashboard tile for admins,
  not buried.

---

## 5. Performance Recommendations

**ClickHouse write patterns.** Append-only, batched, never per-row. Prefer async
inserts or app-batched 1–5k rows. Keep `raw_event` compressed (`ZSTD`, already
set). One insert path (the writer) — no ad-hoc inserts.

**Query optimization.** Physical `ORDER BY (tenant_id, event_time, event_uid)` on
`normalized_events` serves the dominant "tenant + time window" scan (Events,
correlation). Data-skipping bloom-filter indexes on `host/user/src_ip/dst_ip/
event_id/entity_keys/correlation_keys` and `set` indexes on low-cardinality
`severity/category/source_type` cover the filter columns without bloating the sort
key. `windows_event_id` stays typed so rules compare ints, not strings.

**Correlation stays fast.** One indexed pass over the window using
`has(correlation_keys, 'ip:…')` — no per-pivot UNION, no full scan. The window
bound (minutes) caps the working set.

**Rollups.** `event_rollups_hourly/daily` (AggregatingMergeTree, materialized
views) and `top_entities_rollups` back the dashboard and Users lists so those
never scan raw event volume — the single most important dashboard-latency win.

**Alerts at scale.** The MVP computes alerts live from recent events (always
consistent, simple). For large tenants, move to a **detection worker** that writes
the `detections`/`detection_evidence` tables and have python-api read them —
same alert shape, no live-compute cost per request.

**Caching.** Add Redis for the dashboard summary and per-entity profiles
(short TTL, tenant-scoped keys). Cache correlation results only for identical
(anchor, pivots, window) within a few seconds — investigations are exploratory, so
keep TTLs tiny to avoid staleness.

**Dashboard tuning.** Serve counts from rollups; cap `recent_alerts` and top-N
lists; lazy-load nothing the analyst didn't ask for.

---

## 6. Retention & Cost Control

Global defaults (ClickHouse TTLs, already in `db/clickhouse/schema.sql`):

| Data class | Retention | Rationale |
|---|---|---|
| `raw_events` | 90 days | Bulky; for reprocessing/debug + short compliance. |
| `normalized_events` | 13 months | The working investigation set (year + buffer). |
| `detections` | 24 months | Alert history is small and valuable past raw expiry. |
| `detection_evidence` | 24 months | Tracks detections. |
| `correlation_edges` | 13 months | Meaningless once endpoints age out. |
| rollups (hourly/daily) | 90 days / 3 years | Cheap long-range trend. |
| `ingest_errors` | 90 days | Operational. |

**Split raw vs normalized deliberately** (90d vs 13m): raw is bulky and mostly
needed right after ingestion; normalized is what analysts query long-term.

**Per-tenant / per-source overrides** (`retention_policies`, 003_hardening.sql): a
reconciliation job maps overrides onto ClickHouse partition TTLs. `archive=true`
exports partitions to object storage (Parquet) before delete — cheap cold storage
for compliance, re-loadable on demand. Partition-by-month makes both TTL and
archive cheap partition drops, not row deletes.

---

## 7. Observability

**Logs.** Structured JSON per service (request id, tenant id, latency). Ingest logs
per-batch outcome (ok/failed/deduped). No event payloads in logs (PII).

**Core metrics (must-have):**
- Ingest lag = `ingest_time − event_time` (already a distinct field) and
  `source_received_time` for collector→normalize lag.
- Parser-failure rate (dead-letter/total) per source — feeds `degraded` health.
- Queue depth + age of oldest message (backpressure signal).
- Events/sec per source, ClickHouse insert latency, batch sizes.
- Source health (down/degraded/noisy counts).
- API p95 latency for `/events`, `/alerts`, `/correlation`.

`source_ingest_metrics` (ClickHouse) already stores per-connector volume/error
time series behind the Source Health charts.

**Tracing.** Justified only across the ingest→normalize→detect path if latency
debugging demands it; otherwise correlation-ids in structured logs suffice. Don't
add a tracing backend pre-need.

---

## 8. Risks & Trade-offs

| Risk / trade-off | Stance |
|---|---|
| **Live alert compute** is simple + always-consistent but O(events) per request. | Fine at MVP scale; switch large tenants to the materialized detection worker. Documented, bounded by the query window. |
| **At-least-once ingestion** can duplicate on retry. | Accepted: `event_uid` uniqueness + `dedup_hash` prevent corruption; exactly-once isn't worth the complexity. |
| **Cross-DB references** (alert workflow in Postgres, events in ClickHouse) aren't FK-enforced. | Accepted: avoids dual-write coupling; python-api merges at read time; orphan cleanup is a periodic job. |
| **No query language** by design. | Deliberate product stance — structured filters keep it investigation-first; power users get saved searches, not KQL. |
| **Correlation vocabulary is intentionally small** (user/ip/host/eventid/dst_ip/source). | Preserves the one-click mental model; growth requires a deliberate UI + contract change. |
| **Secrets as references only.** | Requires an external vault; worth it — the platform never holds raw secrets. |
| **Legacy tool parity** must hold or analysts lose trust. | Gated by the parity fixtures (`tests/fixtures/legacy-golden/`) before any cutover — see migration plan. |
| ClickHouse ops burden (a second datastore). | Justified by event scale; Postgres alone can't serve the timeline/correlation queries. |

---

## 9. Recommended Post-MVP Roadmap

> **Status update.** Much of the original near/mid-term roadmap is now **done and
> runtime-validated** — see `docs/ARCHITECTURE_bilingual.md` §8 for the full matrix.

**Done since MVP (validated):**
- Real PBKDF2 auth via python-api; disabled-account handling; **failed-login lockout**
  (anti-enumeration + admin unlock); **audit_log** surfaced across security actions.
- Detection **worker** running continuously; materialized `detections`; **Redis removed**
  (poll-based by design — no broker, no cache theater).
- Webhook replay dedup; dead-letter (`ingest_errors`) + retention pruning.
- Scoped **RBAC/ABAC** (`user_scopes`) enforced on rows **and** aggregates, fail-closed.
- Per-tenant retention overrides + internal **scheduler** + **archive-to-object-storage**
  (S3/MinIO, archive-then-delete, fail-safe) + report delivery.
- Inline **rule-config editing** — now **schema-driven** (`rule_configurations.params`) with a
  per-rule popup for rule-specific settings (A2 off-hours, P1 escalation window), worker-applied.
- **Live SNMP** v1/v2c BER decode (v3 safely rejected); **WEC** ingest seam (live reader blocked).
- Confidence-aware detection (`min_confidence` per-rule floor, worker-applied).
- Investigation UX: **delete/mute**, **multi-select bulk actions**, manual **incident** promotion,
  **in-place live updates**, **dark/light theme**, correlation-aware **message drafting**.
- Real component **heartbeats** + honest health.

**Remaining / follow-ups:**
1. Metrics/log shipping + SLO alerts on the platform itself; secret-manager integration.
2. Scheduled report delivery is implemented but **off by default** (`REPORT_DELIVERY_ENABLED=0`).
3. **Per-IP** login throttling (today it's per-email); lifecycle/expiry for archived objects.
4. Live **WEC** WS-Man reader (needs a Windows/WEC lab host); SNMPv3 (needs USM).
5. Surface **casework** (`cases`/`case_notes`/`saved_searches`) and inline enable/disable in the UI.
6. Multi-region / HA ClickHouse; per-tenant resource quotas (only if demand is real).

Explicitly **not** on the roadmap: a query-language-first UX, a customizable SIEM
dashboard builder, or mandatory multi-stage case workflows — these would erode the
Mini UEBA's core strengths.
