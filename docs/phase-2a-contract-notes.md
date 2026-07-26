# Phase 2A — Contract Hardening Notes

Phase 2A refines the contracts and schema *design* before deeper parser/rule
work. It is additive and versioned: every v1 shape still exists and still means
what it did; v2/v1-correlation shapes add structure and forward-compatibility
without breaking the current tool's mental model.

**Artifacts produced this phase**
- `contracts/schemas/canonical-event.schema.v2.json`
- `contracts/schemas/alert.schema.v2.json`
- `contracts/schemas/correlation-response.schema.v1.json`
- `docs/legacy-parity-mapping.md`
- this document

The v1 schemas (`canonical-event.schema.json`, `alert.schema.json`) are marked
DEPRECATED in place and retained as a diff baseline.

---

## §A — Canonical Event Contract v2 (why)

Problems in v1 and how v2 fixes them:

1. **`source_type` was too narrow and Windows-shaped.** v2 splits the taxonomy
   into two axes:
   - `source_type` — the **ingestion channel** (closed enum:
     `file_import / webhook / syslog / snmp / windows_wec / agent`). A new value
     means a new collector — an architectural event.
   - `source_subtype` — the **semantic log kind** (open vocabulary:
     `windows_security_evtx`, `windows_powershell_clixml`,
     `windows_sysmon_operational`, `syslog_rfc5424`, `mft_csv`, …). This is what
     lets one channel (`file_import`) carry Windows Security, PowerShell, and
     future MFT/Registry artifacts without ambiguity.
   - `vendor` / `product` classify the source system itself.
   These four axes are independent, which was the core v1 gap.

2. **Tied to legacy field names.** v2 uses canonical names (`host`, `src_ip`,
   `event_time`) with documented legacy aliases (`computer`, `ip`, `time`) so
   parity holds while the vocabulary generalizes. See `legacy-parity-mapping.md`.

3. **Not structured enough for live/multi-source + Sysmon.** v2 adds
   `source_received_time` (collector receipt, distinct from event/ingest time),
   `provider`, `process_name`, `command_line` (Sysmon/4688-ready),
   `parser_confidence`, and lineage (`connector_id`, `import_job_id`).

4. **Windows numeric EventID vs generic code.** v2 keeps `windows_event_id`
   (typed int, what the rule engine and catalog compare on) separate from
   `event_id` (generic string, cross-source).

5. **One JSON blob did two jobs.** v2 splits `normalized_json` (full machine
   record for reprocessing) from `extracted_fields` (curated, display-ready
   subset for the raw-details panel).

6. **Pivots were implicit.** v2 materializes `entity_keys` (`user/host/ip`) and
   `correlation_keys` (`user/ip/host/eventid`) with a validated grammar — the
   exact vocabulary the correlation panel uses.

Implementation already conforms: `services/common/canonical.py` and
`services/parsers/*` produce v2 events (verified end-to-end against
`sample-data/` in the ingestion MVP).

## §B — Alert Contract v2 (why)

v1 was too minimal for a live platform. v2 adds, without changing any preserved
meaning:
- **Lifecycle vs. judgment split:** `status` (engine-computed:
  `active/resolved/expired`) is now distinct from `disposition` (analyst:
  `open/…/true_positive/false_positive/closed`). v1 conflated them.
- **Timing:** `first_seen`/`last_seen` (evidentiary range) plus
  `created_at`/`updated_at` (operational).
- **Primary entity framing:** `primary_entity_type`/`primary_entity_value`
  resolve "whose alert is this" (A1→ip, A3→user) instead of guessing among
  `affected_user/host/ip`.
- **Multi-source:** `source_types` / `source_count`.
- **Investigation-friendliness:** `summary` (list-row label) vs.
  `evidence_summary` (detail); alert-level `entity_keys`/`correlation_keys`;
  `latest_note`/`notes_count` annotation hooks.
- **Required `confidence`** (1.0 for today's deterministic rules) so consumers
  can rely on its presence.

Preserved from the current tool: `rule_code` (A1…), `evidence_summary` text,
`recommended_action`, event references. Workflow fields (`disposition`,
`assigned_to`, notes) are **not** stored in ClickHouse — `python-api` merges them
from Postgres at read time (see §E).

## §C — Correlation Contract v1 (why)

Phase 1 described the endpoint but never formalized the response. v1 does, while
**preserving the pivot vocabulary exactly** (`user/ip/host/eventid`) and the
window-in-minutes concept. It preserves the current stats block
(`event_types/hosts/ips/alerted_count`) and adds `users`/`source_types`; makes
per-event relationships explicit (`matched_pivots`, `relationship_reason`,
confidence-ready `relationship_strength`); and adds `linked_alerts` and optional
`timeline_buckets`. Request shape is unchanged. See
`correlation-response.schema.v1.json`.

## §D — Parity Layer

Fully specified in `docs/legacy-parity-mapping.md`: field-by-field old→new
tables, how each UI expectation stays valid, the alias-emission strategy during
migration, and the layered parity-test plan (parser parity is implemented;
detection/correlation parity gates in 2B).

## §E — Database Design Refinement (aligned to v2)

**Field placement — ClickHouse only (event-scale, immutable facts):**
all canonical-event v2 fields; detection facts (`rule_code`, `severity`,
`first_seen/last_seen`, `evidence_summary`, `matching_event_ids`); correlation
edges; rollups; `ingest_errors`. Never round-trips through Postgres.

**Field placement — PostgreSQL only (mutable, low-volume, relational):**
alert workflow (`disposition`, `assigned_to`, notes → `alert_dispositions`,
`case_alerts`, `case_notes`); rule config (`rule_definitions` /
`rule_configurations`); connectors/credentials; `file_import_jobs`; tenants/users.
`alert v2`'s `status`/`confidence`/`primary_entity_*` are engine facts → ClickHouse;
its `disposition`/`assigned_to`/`latest_note` are workflow → Postgres, merged by
`python-api`.

**Columns added this phase (already migrated in `app/migrations.py`):**
`normalized_events` gained `schema_version, source_subtype, source_received_time,
windows_event_id, target_user, channel, provider, process_name, command_line,
logon_type, auth_package, parser_confidence, connector_id, import_job_id,
dedup_hash`; new `ingest_errors` dead-letter table. All additive.

**Index / ORDER BY guidance for the v2 fields:**
- Keep `normalized_events` ORDER BY `(tenant_id, event_time, event_uid)` — the
  time-window scan behind Events + correlation.
- Add data-skipping **bloom_filter** indexes on the promoted pivot columns
  `target_user`, and (already planned) `host/user/src_ip/event_id`, plus
  `entity_keys`/`correlation_keys` arrays — so `has(correlation_keys, 'ip:…')`
  and `windows_event_id = 4625` filters skip granules. `set(...)` indexes on the
  low-cardinality `source_subtype`, `provider`, `severity`, `category`.
- `windows_event_id` (typed) is the column detection/rules filter on; index it
  rather than parsing `event_id` strings.

**Correlation query-friendliness:** the panel resolves the anchor's pivot values,
then a single `normalized_events` scan `WHERE tenant_id=? AND event_time BETWEEN
? AND ? AND (has(correlation_keys,'user:jsmith') OR has(correlation_keys,'ip:…'))`.
`correlation_keys` being a validated, indexed array is what keeps this one query,
one pass — no per-pivot UNION.

**Alert evidence links:** stored two ways, as designed in the DB phase —
`detection_evidence` (by detection, chronological) and
`detection_evidence_by_event` (reverse: event→alerts) via materialized view — so
both "evidence of this alert" and "alerts using this event" are primary-key
lookups. `correlation-response.linked_alerts` is produced by joining
`matched_events.event_uid` against `detection_evidence_by_event`.

## §F — Migration-Safe Contract Strategy

- **Versioning:** every payload carries `schema_version`. Event/alert are on
  `"2.0"`; correlation on `"1.0"`. Consumers branch on this field.
- **Backward-compatible additions only:** new fields are added; existing fields
  keep name+meaning. Renames ship WITH the old name as an emitted alias.
- **Deprecation rule:** an alias is removed no sooner than the next major
  contract, announced one version ahead (schedule in
  `legacy-parity-mapping.md §6`).
- **Parity fixtures:** `sample-data/*` are the shared inputs; a
  `tests/fixtures/legacy-golden/` snapshot of the current tool's output is the
  diff baseline (2B).
- **Contract validation in CI:** (1) every `contracts/schemas/*.json` must parse
  and be valid JSON Schema; (2) a round-trip test asserts a
  `services/common/canonical.py` event serializes to something that validates
  against `canonical-event.schema.v2.json`; (3) the parser test-suite
  (`tests/python/`) is the behavioral guard. A `jsonschema`-based validator and a
  GitHub Actions workflow are the concrete 2B task (see §I).

---

## §G — Recommended `architecture.md` updates

Non-breaking doc refinements (apply when convenient; listed so they aren't lost):
1. §5/§6.2: note `canonical-event.schema.v2.json` is the current event contract
   (v1 deprecated).
2. §7 correlation block: point to `correlation-response.schema.v1.json` for the
   formal response; the inline example stays illustrative.
3. Add a one-line "contracts are versioned; see docs/phase-2a-contract-notes.md"
   pointer in §0 or §7.
4. §7 endpoint table: mark `/ingest/upload`, `/ingest/webhook`, `/ingest/syslog`
   as implemented (Phase 2.5), matching `docs/ingestion-mvp.md`.

(These are surgical edits, not a rewrite — the architecture itself is unchanged.)

## §H — Breaking changes intentionally avoided

- Did **not** rename `rule_code` values (A1…R1) — analysts and docs depend on them.
- Did **not** remove any v1 field or the v1 schema files — kept as deprecated
  baselines.
- Did **not** change event-severity casing to match alert-severity casing —
  the lowercase-event / capitalized-alert split is a real current-tool behavior
  that parity depends on.
- Did **not** widen the correlation pivot vocabulary beyond `user/ip/host/eventid`.
- Did **not** collapse `windows_event_id` into a generic `event_id` (would force
  re-parsing in the rule engine).
- Did **not** move alert workflow state into ClickHouse (avoids dual-write drift).
- Did **not** introduce a query language or any new required analyst input.

## §I — Deferred to Phase 2B

- Full `EVENT_DICTIONARY` port (v2 ships the security-relevant subset in
  `event_catalog.py`).
- Detection engine (rules A1–R1) + **detection/correlation parity tests** against
  a committed `tests/fixtures/legacy-golden/` snapshot.
- `jsonschema` contract-validation harness + CI workflow (§F).
- Runtime enforcement of `entity_keys`/`correlation_keys` grammar at write time
  (today it's produced correctly by `canonical.finalize()`; validation is
  advisory).
- Live SNMP BER decoding and live WEC subscription reading (parsers/collectors
  are scaffolded).
- `relationship_strength` weighting beyond the shared-pivot ratio; alert
  `confidence` values < 1.0 once a probabilistic rule exists.

(The §G architecture.md edits were applied in this phase.)
