# Legacy standalone tool (reference implementation)

`index.html` (repo root) and `log-anomaly-detector-palette.html` are the current, working,
single-file client-side Mini UEBA tool. They are **not deprecated by this phase** — they remain
the source of truth for:

- The Windows Event ID catalog (`getEventInfo()` / event map) → ported to
  `services/parsers/event_catalog.py`.
- The detection rule definitions (`runDetection()`, rules A1–A4+) → ported to
  `services/detection/rules/`.
- The correlation pivot model (`runCorrelation()`, `openCorrelationPanel()`) → ported to
  `services/detection/correlation/pivot_engine.py`.
- The parsing logic for EVTX/XML and PowerShell CLIXML (`parseXML`, `parseClixml`,
  `decodeClixml`) → ported to `services/parsers/`.

Before any new service is considered "done," its output must match this tool's output on the
same sample files (see `tests/fixtures/` and architecture.md §8, "Validation gate before
cutover"). Do not delete or rewrite these files until that parity is confirmed and the new
platform has replaced them in daily use.
