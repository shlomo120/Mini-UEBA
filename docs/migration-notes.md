# Migration Notes

Full narrative in `architecture.md` §8. This file is the working checklist for tracking
phase-by-phase progress; update it as phases complete.

## Phase 1 — Repo foundation (this phase)
- [x] Monorepo layout scaffolded (`frontend-php/`, `services/*`, `contracts/`, `infra/`, `docs/`, `tests/`, `sample-data/`)
- [x] `docker-compose.yml` for local dev (postgres, clickhouse, php-web, python-api, python-ingest, collectors, detection-worker). NB: Redis was removed — the stack is poll-based with no queue/broker.
- [x] Canonical event / alert JSON schemas drafted (`contracts/schemas/`)
- [x] Internal API contract drafted (`contracts/openapi/internal-api.yaml`)
- [x] Full database layer designed: PostgreSQL control-plane schema + ClickHouse event-plane schema, indexes, partitioning, retention (`db/postgres/schema.sql`, `db/clickhouse/schema.sql`, `docs/database-design.md`)
- [ ] No behavior change yet — old standalone tool remains the only working product

## Phase 2 — Parser + rule parity
- [x] Port `parseXML` / `parseClixml` / `decodeClixml` → `services/parsers/windows_xml.py`, `windows_clixml.py`
- [x] Port `EVENT_CATALOG` / `getEventInfo()` → `services/parsers/event_catalog.py` (security-relevant subset; full catalog tracked for 2B)
- [x] Port rules A1–R1 (all 15) → `services/detection/rules/` — see Phase 2.7 below
- [x] Parity test: REAL legacy golden fixtures captured from `index.html` (parser/catalog/detection/correlation) under `tests/fixtures/legacy-golden/` with provenance; automated `tests/python/test_legacy_parity.py` (8/8 pass); report `docs/legacy-parity-report.md`. Found+fixed a real parser bug (extract_user SID fallback). Remaining: 74 uncovered catalog ids, correlation-superset sign-off, dashboard-totals metric, rules not yet exercised by fixtures.

## Phase 2A — Contract hardening (DONE)
- [x] Canonical event contract v2 (`contracts/schemas/canonical-event.schema.v2.json`) — source_type/source_subtype split, windows_event_id, target_user, provider/process/command_line, parser_confidence, lineage, validated pivot-key grammar
- [x] Alert contract v2 (`contracts/schemas/alert.schema.v2.json`) — status vs. disposition split, first/last_seen, confidence, primary_entity framing, multi-source fields
- [x] Correlation response contract v1 (`contracts/schemas/correlation-response.schema.v1.json`) — anchor/pivots/window/matched_events/grouped_stats/linked_alerts; pivot vocabulary preserved exactly
- [x] Legacy parity mapping (`docs/legacy-parity-mapping.md`) — old→new field tables, alias emission, layered parity-test plan
- [x] Contract notes (`docs/phase-2a-contract-notes.md`) — rationale, DB refinement, migration safety, breaking-changes-avoided, 2B deferrals
- [x] v1 schemas marked deprecated (retained as diff baseline); architecture.md §5/§6.2/§7 updated to reference versioned contracts

## Phase 2.5 — Ingestion MVP (DONE)
- [x] `python-ingest` FastAPI service: upload / webhook / syslog intake, job tracking, dead-letter path
- [x] Parser registry + file-format sniffing (`services/parsers/registry.py`, `sniff.py`)
- [x] Canonical-event v2 normalization + within-batch dedup (`services/common/canonical.py`, `app/pipeline.py`)
- [x] ClickHouse writer (`raw_events` / `normalized_events` / `ingest_errors`) + Postgres `file_import_jobs` state machine
- [x] Syslog collector (UDP/TCP → HTTP forward); SNMP + Windows/WEC collectors scaffolded
- [x] Sample payloads + unit tests for success and failure paths

## Phase 2.6 — Parser framework hardening (DONE)
- [x] Formal `MatchResult` + `match()` on every parser; `registry.select()` confidence-based auto-selection
- [x] Channel-aware Windows EVTX parser (Security / System / PowerShell-Operational / Sysmon) via `windows_channels.py` — one parser, taxonomy-as-data (no spaghetti)
- [x] Future-ready Sysmon hook (channel profile + universal field map: Image/CommandLine/SourceIp/DestinationIp/User)
- [x] SNMP trap parser fleshed out (trap_oid/enterprise_oid/agent/varbinds + inferred severity); syslog RFC5424 structured-data parsing + facility
- [x] Fixed a latent `sniff()` ordering bug (syslog PRI lines misrouted to XML)
- [x] Developer docs: `docs/parser-framework.md` (how to add a parser) + `docs/normalization-examples.md` (before/after per source)
- [x] Tests: 31 pure-parser tests pass; 5 new channel/SNMP/syslog events validated against canonical v2 schema

## Phase 2.7 — Detection & correlation engine (DONE)
- [x] All 15 rules ported (A1–A5, P1–P4, L1–L2, X1–X3, R1) as source-aware modules under `services/detection/rules/`
- [x] Source-aware signals (`signals.py`): A1/R1 work cross-source (Windows + syslog/webhook); Windows-only rules ignore other sources; confidence folds in parser confidence
- [x] Alert model (`models.py`) emitting `alert.schema.v2.json`; deterministic alert_id; evidence-based (anchor/supporting); grouping merges same rule+entity firings
- [x] Correlation engine (`correlation/pivot_engine.py`) emitting `correlation-response.schema.v1.json`; pivots user/ip/host/eventid + additive dst_ip/source (Part D); linked_alerts, grouped_stats, relationship reasons
- [x] Alert-detail evidence bundle (`evidence.py`); enriched OpenAPI for `/alerts/{id}` and `/correlation`
- [x] Seeded scenarios (`seed_scenarios.py`) + runnable `python -m services.detection.demo`
- [x] Tests: 19 detection/correlation/alert tests (50 total in `tests/python/`); all alerts + correlation validated against their schemas
- [x] Correlation contract v1 pivotKind extended with dst_ip/source (backward-compatible enum addition)

## Phase 3 — File upload cutover / product UI (DONE)
- [x] `python-api` data layer built (dashboard/events/alerts/correlation/entities/connectors/health/imports/settings) reusing the detection engine + parsers
- [x] `frontend-php` product UI: all 12 pages, router, ApiClient (BFF), session auth + RBAC, dark theme, responsive
- [x] File imports page proxies uploads to `python-ingest`; import history from `file_import_jobs`
- [x] Dashboard/Alerts/Events/Users read from `python-api`; alerts computed live from normalized events
- [x] Correlation drawer wired to `POST /api/v1/correlation` — one click from any event or evidence row
- [ ] Old standalone tool kept available read-only during trust-building period

## Phase 3.5 — Connector management (DONE)
- [x] Connector model additions (`db/postgres/002_connectors.sql` + idempotent startup migration): label, tags, rate limit, sample payload, richer health (24h volume, noisy flag)
- [x] Connector CRUD + enable/disable + credential-metadata (secret refs only), all connector types (webhook/syslog/windows/snmp/file/sysmon-path)
- [x] Health classification (healthy/noisy/degraded/down/unknown) + Source Health page + dashboard roll-up
- [x] Test-event framework: normalize a payload through the real parsers with no storage (sample preview + confidence check)
- [x] Admin UI screens + per-type onboarding flows (`docs/connector-onboarding.md`); operational pages separated from analyst flow

## Phase 4 — Live sources
- [x] Webhook connector (`POST /api/v1/ingest/webhook`, API-key auth)
- [x] Syslog collector (RFC3164/RFC5424, raw preservation)
- [~] SNMP trap collector (scaffold: parser + collector wired; live BER decode deferred)
- [~] Windows/WEC collector (scaffold; file-based Windows import fully supported today)

## Phase 4 — Production hardening & migration design (DONE)
- [x] Hardening schema: `audit_log`, `retention_policies`, `webhook_delivery_dedup` (`db/postgres/003_hardening.sql`)
- [x] Production-readiness doc: checklist, security model, reliability/retry, dead-letter, performance, observability, retention, risks, roadmap (`docs/production-readiness.md`)
- [x] Migration plan from the standalone tool: preserved vs. moved, old-export import, detection mapping, parity gate, staged rollout, offline companion (`docs/migration-plan.md`)

## Phase 5 — Multi-tenant hardening (roadmap; see production-readiness §9)
> Most of this is now **done** — see `docs/ARCHITECTURE_bilingual.md` §8 for the validated matrix.
- [x] Real Postgres-backed auth (PBKDF2 via python-api) + **audit_log** surfacing + failed-login lockout
- [x] Scope enforcement (`user_scopes`) across `python-api` queries — rows **and** aggregates, fail-closed
- [x] Materialized `detections` **worker** (poll-based; **Redis removed** — no queue/broker/cache); webhook replay dedup
- [x] Per-tenant retention overrides + internal scheduler + **archive-to-object-storage** (S3/MinIO, fail-safe)
- [ ] Secret-manager integration; per-tenant rate limits/quotas; metrics/SLO shipping
- [ ] Legacy detection/correlation golden fixtures gating CI
