# Legacy Parity Mapping (Phase 2A)

The single source of truth for how the **current standalone tool's** field
vocabulary maps onto the **canonical v2 / alert v2 / correlation v1** contracts,
how the existing UI expectations stay valid, and how parity is *tested*, not
asserted.

Grounding: the "old" columns below are the literal fields produced by
`parseEventNode()` / `parseClixml()` / `runDetection()` / `runCorrelation()` in
`index.html`. The "new" columns are the fields now produced by
`services/parsers/*` and `services/common/canonical.py`. Nothing in the old
vocabulary was dropped — every field is either preserved by name, renamed with a
documented alias, or promoted from inside a blob to a first-class column.

---

## 1. Event field mapping (old JS → canonical v2)

| Current tool (JS) | Canonical v2 | Kind | Notes |
|---|---|---|---|
| `eventId` (number) | `windows_event_id` (int) + `event_id` (string) | split | Numeric kept typed for parity with the rule engine and `EVENT_DICTIONARY`; `event_id` is the cross-source string form. |
| `recordId` | `extracted_fields.EventRecordID` | preserved | Not a pivot; lives in the display-ready blob. |
| `time` / `timeStr` | `event_time` (ISO8601) | renamed | Same instant; always UTC ISO. |
| — (implicit "now") | `ingest_time` | new | When normalization finished. |
| — | `source_received_time` | new | Collector receive time (live sources). |
| `computer` | `host` | alias | `host` is canonical; `computer` documented as legacy alias. |
| `user` | `user` | unchanged | Same name and meaning (subject/acting user). |
| `userDisplay` | (derived in UI) | dropped-as-column | `cleanUsername()` presentation is a UI concern; the raw `user` is authoritative. Ported as `clean_username()` in `windows_xml.py` for display parity. |
| `targetUser` | `target_user` | promoted | Was extracted ad hoc; now a first-class, filterable/correlatable column. |
| `ip` | `src_ip` | alias | `src_ip` canonical; `dst_ip` added for multi-hop sources. |
| `logonType` | `logon_type` | preserved | Rule A4 depends on `'3'`. |
| `authPackage` | `auth_package` | preserved | Rule A4 depends on `'NTLM'`. |
| `channel` | `channel` | unchanged | |
| — | `provider` | new | Event provider / syslog facility / Sysmon provider. |
| `groupName` | `extracted_fields.GroupName` | preserved | Display blob (rules P2 use it, read from there or normalized_json). |
| `taskName` | `extracted_fields.TaskName` | preserved | Rule X1. |
| `serviceName` | `extracted_fields.ServiceName` | preserved | Rule X2. |
| `raw` / `rawXml` | `raw_event` | renamed | Denormalized original for instant drill-down. |
| `getEventInfo(id).title` | `title` | derived-parity | Same catalog (`event_catalog.py`). |
| `getEventInfo(id).category` | `category` | derived-parity | Drives the category pills. |
| `getEventInfo(id).severity` | `severity` (lowercase) | derived-parity | Event severity stays lowercase, exactly like `EVENT_DICTIONARY`. |
| (pivot inputs, implicit) | `entity_keys` / `correlation_keys` | new-explicit | Materialize the pivots the tool computed on the fly: `user/host/ip` and `user/ip/host/eventid`. |

---

## 2. Alert field mapping (old `runDetection()` → alert v2)

| Current tool (JS) | Alert v2 | Kind | Notes |
|---|---|---|---|
| `id` | `alert_id` (+ `id` alias) | renamed | `id` still emitted during migration. |
| `rule` | `rule_code` | renamed | The stable A1…R1 identifier; never renamed again. |
| `name` | `rule_name` | renamed | |
| `severity` (capitalized) | `severity` | unchanged | Alert severity stays **capitalized** (`Critical`) — deliberately different casing from event severity, preserving the current tool's own convention. |
| `time` | `first_seen` (+ `last_seen`) | expanded | Single timestamp becomes a first/last range for live, extending alerts. |
| `user` | `affected_user` | renamed | |
| `host` | `affected_host` | renamed | |
| `ip` | `src_ip` (+ `affected_ip` alias) | renamed | `dst_ip` added. |
| `evidence` | `evidence_summary` | renamed | Same human evidence text (e.g. "6x EventID 4625 …"). |
| `action` | `recommended_action` | unchanged-meaning | |
| `events[]` | `matching_event_ids[]` + `evidence_count` | renamed | Event references now by `event_uid`; count promoted. |
| — | `primary_entity_type` / `primary_entity_value` | new | Resolves "whose alert is this" between user/host/ip. |
| — | `confidence`, `status`, `source_types`, `summary`, `disposition`, … | new | Platform fields; see alert.schema.v2.json. |

---

## 3. Correlation field mapping (old `runCorrelation()` → correlation v1)

| Current tool (JS) | Correlation v1 | Notes |
|---|---|---|
| pivot event | `anchor_event` | The clicked event; offset 0. |
| `activePivots` (`user/ip/host/eventid`) | `requested_pivots` | **Identical vocabulary** — the hard constraint of Phase 2A. |
| `windowMinutes` | `effective_window_minutes` | Server may clamp; value echoed. |
| `results[]` | `matched_events[]` | Sorted by time; each carries `time_offset_seconds` (the ±diff column). |
| `results.length` | `matched_count` | |
| stats `{event_types, hosts, ips, alerted_count}` | `grouped_stats.{event_types, hosts, ips, alerted_count}` | Preserved verbatim; `users` + `source_types` added. |
| per-row "same ip/user" highlight | `matched_pivots` + `relationship_reason` | Made explicit and machine-readable. |
| `hasAlert` flag | `matched_events[].has_alert` + `linked_alerts[]` | |

---

## 4. How current UI expectations stay valid

- **Category pills / channel dropdown / severity badges** read `category`,
  `channel`, `severity` — all present with the same values the catalog produced.
- **Alerts table columns** (severity, rule, time, user, host, ip, evidence)
  map to `severity`, `rule_code`/`rule_name`, `first_seen`, `affected_user`,
  `affected_host`, `src_ip`, `evidence_summary` — same cells, same meaning.
- **Correlation panel** renders `anchor_event`, pivot chips from
  `requested_pivots`, the ±offset from `time_offset_seconds`, and the stats strip
  from `grouped_stats` — one-click flow unchanged.
- **Alias emission during migration:** `python-api` emits BOTH the new field and
  the deprecated alias (`id`, `affected_ip`, `event_count`; `computer`, `ip`)
  with identical values, so a PHP view written against either name works. Aliases
  are removal-scheduled no earlier than a v3 contract (tracked in §6).

---

## 5. Parity test strategy (fixtures → assertions)

Parity is proven by running the **same input** through the old tool and the new
pipeline and diffing **normalized outputs**, not internal representations.

**Layers:**
1. **Parser parity (implemented, `tests/python/`):** each `sample-data/*` fixture
   is parsed and asserted field-by-field against the values the current tool
   produces for the same file (event count, `windows_event_id`, `user`, `src_ip`,
   `logon_type`, `severity`, `category`, `title`).
2. **Enrichment parity:** `event_catalog.py` must return the same
   title/category/severity as `getEventInfo()` for every EventID in a fixture.
   Test: iterate the catalog subset, compare to a JSON snapshot exported from the
   current tool.
3. **Detection parity (Phase 2B, pending the engine):** run A1–R1 over a fixture
   and assert the produced alerts (rule_code, evidence_summary text, matching
   event set) equal the current tool's `runDetection()` output.
4. **Correlation parity (Phase 2B):** for a fixed anchor + pivots + window,
   assert `matched_events` (by `event_uid`↔recordId mapping), `grouped_stats`,
   and ordering equal `runCorrelation()`.

**The parity gate (from architecture.md §8):** for the shared fixtures, dashboard
totals, alert counts/evidence, and correlation results for a fixed pivot event
must match before the legacy tool is retired. Parser + enrichment layers are the
part gate-able today; detection/correlation layers gate in 2B.

**Fixtures:** `sample-data/windows-events/failed-logons.xml`,
`powershell-export.clixml`, `sample-data/syslog/sample.log`,
`sample-data/webhook/alert.json`, `sample-data/snmp/trap.json`. A snapshot of the
current tool's parsed output for the two Windows fixtures should be committed
under `tests/fixtures/legacy-golden/` as the diff baseline (Phase 2B task).

---

## 6. Alias handling & deprecation schedule

| Alias (still emitted) | Canonical field | Contract that may remove it |
|---|---|---|
| event: `computer` | `host` | v3 |
| event: `ip` | `src_ip` | v3 |
| event: `eventId` (number) | `windows_event_id` | v3 |
| alert: `id` | `alert_id` | v3 |
| alert: `affected_ip` | `src_ip` | v3 |
| alert: `event_count` | `evidence_count` | v3 |

Rule: an alias is never removed in the same major version that introduced its
replacement, and removal is always announced one contract version ahead.
