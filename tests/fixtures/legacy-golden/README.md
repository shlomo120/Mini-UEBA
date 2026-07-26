# legacy-golden — parity diff baseline (Phase 2B)

Reserved for **golden snapshots of the current standalone tool's output**, used
as the diff baseline for the parity gate (see `docs/legacy-parity-mapping.md §5`
and `docs/phase-2a-contract-notes.md §F`).

Planned contents (Phase 2B):
- `failed-logons.events.json` — the parsed events the current `index.html`
  produces for `sample-data/windows-events/failed-logons.xml` (eventId, user, ip,
  logonType, severity, category, title), exported via a small harness.
- `powershell-export.events.json` — same, for the CLIXML fixture.
- `failed-logons.detections.json` — `runDetection()` output over that fixture.
- `failed-logons.correlation.json` — `runCorrelation()` output for a fixed
  anchor + pivots + window.

Parity tests in `tests/python/` will diff the new pipeline's normalized output
against these snapshots. The parser/enrichment layers are gate-able now; the
detection/correlation snapshots land with the detection engine in Phase 2B.
