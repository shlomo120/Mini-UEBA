# Legacy Parity Report

Parity of the new platform against the standalone Mini UEBA reference tool
(`index.html`), measured with **real golden outputs**, not synthetic assumptions.

- Golden fixtures: `tests/fixtures/legacy-golden/` — captured by executing the
  legacy tool's own JS (`parseXML`, `runDetection`, `getEventInfo`,
  `EVENT_DICTIONARY`, the `runCorrelation` filter) on the shared `sample-data/`
  files. Full method + regeneration steps in `tests/fixtures/legacy-golden/PROVENANCE.md`.
- Automated tests: `tests/python/test_legacy_parity.py` — runs the new parsers /
  engine / correlation in-process over the same files and classifies every
  difference. **8/8 pass** (verified locally, no DB required).
- Classification key: **[EXACT]** identical · **[ADDITIVE]** new does more,
  legacy unaffected · **[BUG]** new lost/changed legacy behavior (must fix) ·
  **[COVERAGE]** legacy behavior the new tool hasn't ported yet.

## Summary by area

| Area | Status | Notes |
|---|---|---|
| Parser — core fields | ✅ EXACT | eventId, event_time (ms), host, ip, logon_type, auth_package, channel, target_user all match. |
| Parser — user identity | ✅ EXACT (after fix) | Fixed a real bug (below). Identity matches modulo cleaning. |
| Parser — extra extraction | ➕ ADDITIVE | New extracts Sysmon `SourceIp` (legacy blind to it). |
| Catalog (EventID→title/cat/sev) | ✅ EXACT on covered ids · ⚠ COVERAGE | 28/30 new ids match legacy exactly; 2 new-only (additive); **76 legacy ids not yet ported**. |
| Detection — rule set | ✅ EXACT | Same 5 rules fire: A2, A4, A5, P3, X2. |
| Detection — primary entity | ➕ ADDITIVE (by design) | A4/X2 use host framing (alert v2 `primary_entity`); same evidence. |
| Correlation | ➕ ADDITIVE | New is a strict superset of legacy matches; finds 2 more (Sysmon) via user normalization. |
| Dashboard | ⚠ COVERAGE / structural | Detection severity distribution matches; totals not directly comparable (live time-windowed vs. per-session). |

## Bug found and fixed (this phase)
**Parser `extract_user` dropped two legacy fallback branches** (`UserData` scan
and the `System>Security` `UserID` SID fallback). Effect: PowerShell/Operational
**EventID 4104** returned `user="SYSTEM"` instead of the actor SID
`S-1-5-21-…-1104` that legacy extracts. Fixed in `services/parsers/windows_xml.py`
by restoring both branches in legacy order. Verified in-process **and live**
(re-ingested the file; stored `user` is now the SID). Parser user-identity parity
is now EXACT.

## Detail by area

### Parser (`test_parser_core_fields`, `_user_identity`, `_title_category`)
- **[EXACT]** For all 12 events across 5 files: `windows_event_id`, `event_time`
  (compared at millisecond precision — legacy JS `Date` is ms, new keeps µs; same
  instant), `host`, `src_ip`, `logon_type`, `auth_package`, `channel`,
  `target_user`.
- **[EXACT]** User identity after normalization: legacy keeps the raw account in
  `user` (`CORP\jsmith`, `WIN10-FIN-042$`) and the cleaned form in `userDisplay`;
  the new canonical `user` is the cleaned form. Stripping domain / `$` /
  ` (machine)` yields the same identity for every event (incl. the fixed 4104 SID).
- **[ADDITIVE]** Sysmon EventID 3: new `src_ip=10.0.0.15` from `SourceIp`; legacy
  leaves `ip` empty (never looks at `SourceIp`).
- **[ADDITIVE]** Sysmon EventID 1/3 categorization (below).

### Catalog (`test_catalog_*`)
- **[EXACT]** 28 EventIDs are in both catalogs → title/category/severity match
  byte-for-byte.
- **[ADDITIVE]** 2 new-only ids (`4723`, `4756`) not in the legacy dictionary.
- **[COVERAGE]** The new catalog ports **30 of the legacy 104** EventIDs. For the
  74 uncovered ids the new tool falls back to range heuristics, so titles differ
  (e.g. EventID **7036**: legacy `"Service State Changed"` vs new `"EventID 7036"`).
  Sysmon 1/3: legacy `category:"Unknown"`/`"EventID N"`, new `category:"Sysmon"`
  (channel-aware) — **[ADDITIVE]**, an improvement, but a documented divergence.

### Detection (`test_detection_*`)
- **[EXACT]** Over the 12-event corpus, both tools fire exactly **A2, A4, A5, P3,
  X2** (no extras, none missed). A1 correctly does not fire (only 3× 4625 < 5).
- **[ADDITIVE / by design]** Primary-entity framing: legacy labels each alert's
  `user`; alert v2 sets `primary_entity` — host-centric for A4 (`host:WIN10-FIN-042`
  vs legacy `user:jsmith`) and X2 (`host:…` vs legacy `SYSTEM`). Same underlying
  evidence event; the analyst-facing "whose alert" framing is intentionally
  entity-typed now. A2/A5/P3 primary entities match legacy after normalization.

### Correlation (`test_correlation_superset_of_legacy`)
- Fixed anchor (first 4625, `jsmith`/`203.0.113.44`), pivots `[user, ip]`, 60-min
  window.
- **[ADDITIVE]** New is a **strict superset**: it returns all 5 events legacy did
  (3× 4625 + 2× 4624) **plus 2 more** — the Sysmon events for `jsmith`. Legacy
  missed them because it compared the raw `CORP\jsmith`; the new tool normalizes
  `user`, so correlation-by-user correctly links them. Invariant asserted: the new
  result never loses a legacy match. `grouped_stats` differ accordingly
  (event_types 4 vs 2) — expected, driven by the additive matches.
- **Product note:** broader correlation recall is almost certainly desirable, but
  it is a behavior change from legacy and should get explicit product sign-off
  before cutover.

### Dashboard
- No standalone automated dashboard-parity test: the models aren't directly
  comparable. Legacy renders totals for the single uploaded batch; the new
  Dashboard reads persisted rollups over a rolling time window and shows
  live/multi-source data. The **detection severity distribution** is comparable
  and matches (Critical 1 / High 2 / Medium 2 over the sample corpus). Direct
  numeric total parity is **[COVERAGE]** — deferred as not a like-for-like metric.

## Cutover gate status
- **Parser, catalog (covered subset), and detection: parity PROVEN and green.**
  Safe to gate cutover on `test_legacy_parity.py` for these areas.
- **Blocking before full cutover:**
  1. **Catalog coverage** — port the remaining 74 legacy EventIDs into
     `event_catalog.py` (mechanical; golden is `catalog.json`). Until then, titles
     for uncovered ids diverge.
  2. **Correlation behavior change** — obtain product sign-off that the additive
     (superset) correlation recall is intended.
- **Non-blocking (documented, accepted):** Sysmon-aware categorization, Sysmon
  `SourceIp` extraction, alert v2 primary-entity framing, µs vs ms time precision.

## Remaining parity gaps (exact)
1. Event catalog: 74/104 legacy EventIDs not yet in `event_catalog.py`.
2. Correlation: superset behavior needs product acceptance (or an opt-in legacy-
   strict mode) before it counts as "parity" rather than "improvement".
3. Dashboard: no like-for-like totals metric defined; needs a comparable
   definition if dashboard numeric parity is required for the gate.
4. Rules not exercised by the current fixtures (A1 brute force, A3 impossible
   travel, P1/P2/P4, L1/L2, X1, X3, R1) have unit coverage in the engine tests but
   **no legacy-golden comparison** yet — extend `sample-data/` + golden capture to
   cover them for full detection parity.
