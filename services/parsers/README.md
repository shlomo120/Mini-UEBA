# parsers

Shared, source-agnostic parsing library. Pure functions/classes only — no I/O,
no DB, no network — so the same code runs in `python-ingest` (live
normalization) and is unit-testable without any infrastructure.

## Layout
- `base.py` — `BaseParser` interface, `ParsedEvent`/`ParsedError` outcomes, and
  `MatchResult` (parser self-assessed confidence). Every input record yields
  exactly one outcome — the "no silent event loss" contract.
- `registry.py` — `ParserRegistry` + default `REGISTRY`. Lookup by name, by
  `(source_type, payload_format)` hint, or `select()` (confidence-based
  auto-selection via each parser's `match()`).
- `sniff.py` — fast extension/content heuristic; the fallback for `select()`.
- `event_catalog.py` — port of `EVENT_DICTIONARY` / `getEventInfo()`
  (title/category/severity/channel per Windows EventID).
- `windows_channels.py` — channel→taxonomy profiles + the universal EventData
  field map. Add a Windows channel (incl. Sysmon) here, not a new parser.
- `windows_xml.py` — CHANNEL-AWARE EVTX XML: one parser for Security, System,
  PowerShell/Operational, and Sysmon/Operational.
- `windows_clixml.py` — PowerShell CLIXML (`parseClixml` port).
- `syslog_rfc.py` — RFC5424 (incl. structured data) + RFC3164; preserves
  unparseable lines.
- `webhook_json.py` / `generic_json.py` / `generic_csv.py` — flexible alias-based mapping.
- `snmp_trap.py` — trap_oid/enterprise_oid/agent/varbinds + inferred severity
  (accepts pre-decoded trap JSON; live BER decode lives in collector-snmp).

## Docs
- `docs/parser-framework.md` — architecture + **how to add a new parser**.
- `docs/normalization-examples.md` — before/after per source.

## Adding a source
Create a `BaseParser` subclass in its own module (implement `parse()` and
`match()`) and register it in `registry.build_default_registry()`. For a new
Windows channel, add an entry to `windows_channels.py` instead. Nothing in the
pipeline changes.
