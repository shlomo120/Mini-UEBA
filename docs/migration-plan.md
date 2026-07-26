# Migration Plan — Standalone Mini UEBA → New Platform

How analysts move from the single-file `index.html` tool to the platform **without
a disruptive cutover and without losing the ability to investigate**. The old
workflow stays usable the whole way; trust is earned with parity, not mandated.

Companion to `docs/production-readiness.md`. The phase-by-phase build status is in
`docs/migration-notes.md`.

## Principles
- **The old tool keeps working** as an offline companion until analysts choose the
  new one — never force a flag-day.
- **Prove parity before trust.** Same input → same dashboard counts, same alerts,
  same evidence, same correlation. Gated by fixtures, not opinion.
- **Preserve the mental model.** Upload-and-investigate, evidence-first alerts,
  one-click correlation, user-centric view — all carried forward unchanged.

## What is preserved vs. what moves

| Current tool | New platform | Preserved for the analyst? |
|---|---|---|
| Upload `.xml`/EVTX/CLIXML → parse in browser | Upload on **File imports** → `python-ingest` parses server-side | Yes — same "drop a file, see results" flow |
| `EVENT_DICTIONARY` / `getEventInfo()` | `services/parsers/event_catalog.py` | Yes — same titles/categories/severities |
| `runDetection()` rules A1–R1 | `services/detection/rules/*` | Yes — same rule codes, thresholds, evidence text |
| `runCorrelation()` pivots | correlation engine + drawer | Yes — same user/ip/host/eventid pivots (+dst_ip/source) |
| Dashboard / Alerts / Events / Users | same five views in `frontend-php` | Yes — same layout, pills, filters |
| In-browser memory / `localStorage` | ClickHouse + Postgres | Improved — persists, larger datasets, multi-user |
| — (no live data) | connectors (syslog/webhook/SNMP/WEC) | Additive — same views, more sources |

## Importing old export files
The exact files the current tool consumes are first-class inputs to the new one:
- **EVTX XML** ("Save All Events As XML") → `evtx_xml` parser (channel-aware).
- **PowerShell CLIXML** (`Export-Clixml`) → `clixml` parser.
Both are auto-detected by the file sniffer on upload — an analyst's existing export
files import with zero changes. JSON/CSV/syslog files are also accepted.

## Mapping old detections into the new engine
The rule set was ported 1:1 (codes, thresholds, windows, evidence/action text),
so an alert that fired in the old tool fires in the new engine on the same events.
The alert **shape** is richer (alert v2: first/last_seen, confidence,
primary_entity, source_types, disposition) but every old concept maps directly
(`docs/legacy-parity-mapping.md`): `rule`→`rule_code`, `evidence`→`evidence_summary`,
`events[]`→`matching_event_ids`, etc. Deprecated aliases are still emitted during
migration so nothing consuming the old names breaks.

## Parity gate (the trust mechanism)
Before retiring the old tool for a given workflow, the new pipeline must match it
on shared fixtures (`sample-data/` + committed golden snapshots in
`tests/fixtures/legacy-golden/`):
1. **Parser parity** — field-by-field on the same EVTX/CLIXML files (implemented,
   `tests/python/`).
2. **Catalog parity** — same title/category/severity per EventID.
3. **Detection parity** — same alerts (rule, evidence set, evidence text) from
   `runDetection()` vs. the engine on a fixture.
4. **Correlation parity** — same related events + stats for a fixed anchor/pivots/
   window.
Parser + catalog gate today; detection + correlation snapshots are the remaining
2B task (see production-readiness roadmap).

## Keeping the old HTML tool as a companion
`index.html` is retained under `docs/legacy/` as (a) the parity reference
implementation and (b) an **offline companion**: an analyst with a one-off export
and no platform access can still open the single file and investigate. It is never
deleted before parity is confirmed and the platform is in daily use; even then it
stays available offline because that zero-dependency capability is genuinely
valuable.

## Staged rollout

**Stage 0 — Foundations (done).** Repo, contracts, DB schema, ingestion, parsers,
detection/correlation engine, python-api, PHP UI, connectors. Old tool unchanged.

**Stage 1 — Shadow / parity.** Stand up the platform alongside the old tool. Run
the parity gate on real export files. Analysts keep using the old tool; a lead
validates the new one produces identical results. No user impact.

**Stage 2 — Opt-in upload.** Invite analysts to upload the same files to the new
**File imports** page and compare. They keep the old tool as fallback. Success
metric: analysts prefer the new Events/Alerts/Correlation on their own.

**Stage 3 — Live sources (additive).** Onboard one low-risk connector (e.g. a
syslog source) per the onboarding flows. This is net-new capability the old tool
never had; it can't regress the file workflow.

**Stage 4 — Primary tool.** New platform becomes the default entry point.
Old tool stays available (offline companion). Enable multi-user/tenant, retention
policies, audit logging.

**Stage 5 — Scale hardening.** Detection worker + materialized detections, caching,
per-tenant limits — transparent to analysts.

**Rollback:** every stage is reversible because the old tool never stops working
and the platform is additive. There is no destructive cutover to roll back from.

## Migration risks (see also production-readiness §8)
- **Parity drift** → gated by fixtures before each retirement step; deprecated
  aliases protect old field names.
- **Analyst friction** → opt-in stages, old tool always available, identical
  mental model; correlation stays one click.
- **Data volume surprises at go-live** → load-test before Stage 3; batching +
  rollups + TTLs sized in advance.
- **Secret/connector misconfig** → the test-event framework validates a source's
  normalization before it's enabled.
