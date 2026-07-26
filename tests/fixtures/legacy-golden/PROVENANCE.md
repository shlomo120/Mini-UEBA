# Legacy golden fixtures — provenance

These fixtures are **real outputs of the standalone Mini UEBA reference tool**
(`index.html`), not synthetic assumptions. They are the cutover parity baseline.

## How they were produced
- Date captured: **2026-07-23**
- Source of truth: `index.html` at the repo root (the standalone tool), loaded
  unmodified in a browser served by `python -m http.server` from the repo root.
- The tool's own global functions were executed against the **exact same sample
  files** the new platform ingests (`sample-data/windows-events/*`):
  - `catalog.json` ← `EVENT_DICTIONARY` (all 104 entries) exported verbatim.
  - `parser.json` ← `parseXML(<file text>)` per file; fields taken directly from
    the returned event objects; `title/category/severity` from
    `getEventInfo(eventId)`.
  - `detections.json` ← `runDetection(allEvents, getDefaultSettings())` over the
    concatenation of the 5 sample files (12 events).
  - `correlation.json` ← the exact `runCorrelation()` pivot filter reproduced in
    JS (window ±minutes around the anchor, `activePivots.some(match)`), for a
    fixed anchor (first EventID 4625) with pivots `[user, ip]` and a 60-minute
    window.

## How to regenerate
1. `python -m http.server 8899` from the repo root.
2. Open `http://localhost:8899/index.html` in a browser.
3. In the console, run the capture snippets documented in
   `docs/legacy-parity-report.md` (they use synchronous `XMLHttpRequest` to fetch
   each `sample-data/...` file, then call `parseXML` / `runDetection` /
   `getEventInfo` / the `runCorrelation` filter).

## Notes / known legacy quirks captured faithfully (do not "fix" in the golden)
- Legacy `user` is the **raw** account (e.g. `CORP\jsmith`, `WIN10-FIN-042$`);
  `userDisplay` is the cleaned form. The CLIXML path leaves `userDisplay` empty.
- Legacy has **no Sysmon awareness**: Sysmon EventIDs 1/3 resolve to
  `category: "Unknown"`, `title: "EventID N"`.
- Legacy `getEventInfo` covers **104** EventIDs.
