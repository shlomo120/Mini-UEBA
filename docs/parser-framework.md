# Parser & Normalization Framework

How the platform turns any source into one investigation-ready canonical event,
and **how to add a new parser**. Code lives in `services/parsers/`; the canonical
model in `services/common/canonical.py`; the contract in
`contracts/schemas/canonical-event.schema.v2.json`.

## Design goals honored
- **Normalize for investigation, not just storage** — every event yields the
  same pivot keys (`entity_keys` = user/host/ip, `correlation_keys` =
  user/ip/host/eventid) so correlation and UEBA work identically across sources.
- **Modular & testable** — one small module per source, pure functions, no I/O.
- **Raw fidelity preserved** — the untouched original is kept (`raw_events` table
  + a denormalized `raw_event` on each event); source-specific fields land in
  `extracted_fields`.
- **No parser spaghetti** — Windows Security/System/PowerShell/Sysmon all flow
  through ONE channel-aware EVTX parser; per-channel behavior is data
  (`windows_channels.py`), not branches.

## Building blocks

| Piece | File | Role |
|---|---|---|
| `CanonicalEvent` | `services/common/canonical.py` | The normalized event; `finalize()` fills ids, timing, pivot keys. |
| `BaseParser` | `parsers/base.py` | Interface: `parse()` + `match()`. `_new_event()` pre-stamps provenance. |
| `ParsedEvent` / `ParsedError` | `parsers/base.py` | Per-record outcome — event **or** error, never nothing. |
| `MatchResult` | `parsers/base.py` | A parser's self-assessed fitness (`confidence` 0..1). |
| `ParserRegistry` | `parsers/registry.py` | Lookup by name, by hint, or `select()` by confidence. |
| `sniff()` | `parsers/sniff.py` | Fast extension/content heuristic (fallback for `select`). |
| `windows_channels.py` | — | Channel→taxonomy + universal EventData field map. |

## The core contract: no silent loss

`parse(raw, meta)` yields one outcome **per input record**:
- `ParsedEvent(event)` — a normalized `CanonicalEvent`.
- `ParsedError(reason, raw_fragment, ...)` — a dead-lettered record.

The pipeline asserts `len(events) + len(errors)` accounts for every record. A
single bad record never aborts the batch.

## Auto-selection strategy

Each parser implements `match(filename, head) -> MatchResult`. The registry's
`select()` asks every parser and picks the highest confidence (ties → registration
order). Example confidences today: CLIXML `0.97`, EVTX-by-extension `0.95`, syslog
PRI `0.90`, SNMP trap JSON `0.90`, JSON file `0.70`. Parsers reachable only via an
endpoint (the webhook parser) return `NO_MATCH` so they never auto-select for
files. Explicit `parser=` (from a connector) always wins over `select()`.

## Canonical fields (top-level, stable)

`tenant_id, event_uid, event_time, ingest_time, source_type, source_subtype,
vendor, product, category, severity, host, user, target_user, src_ip, dst_ip,
event_id, windows_event_id, title, message, parser_name, parser_version,
parser_confidence, channel, provider, process_name, command_line, logon_type,
auth_package, raw_event, normalized_json, extracted_fields, entity_keys,
correlation_keys, tags` — full definitions and required/nullable in the v2 schema.
**Rule of thumb:** if a field is a filter/pivot/timeline/alert input, it's
top-level; everything else goes in `extracted_fields` (kept for the raw-details
panel) and `normalized_json` (full machine record).

---

## How to add a new parser

### 1. Create the module
`services/parsers/my_source.py`:

```python
from __future__ import annotations
from typing import Dict, Iterator, Optional
from .base import BaseParser, MatchResult, NO_MATCH, ParsedError, ParsedEvent, ParseOutcome


class MySourceParser(BaseParser):
    name = "my_source"                 # unique; how connectors pin it
    version = "1.0.0"
    source_type = "webhook"            # ingestion channel (closed enum)
    source_subtype = "my_vendor_alert" # semantic log kind (open vocabulary)
    payload_formats = ("json",)        # (source_type, fmt) hints for the registry

    def match(self, filename: str, head: bytes, meta: Optional[Dict] = None) -> MatchResult:
        text = head.decode("utf-8", "replace")[:2000]
        if '"my_vendor"' in text:
            return MatchResult(0.9, "json", "my_vendor signature")
        return NO_MATCH

    def parse(self, raw: bytes, meta: Optional[Dict] = None) -> Iterator[ParseOutcome]:
        import json
        try:
            records = json.loads(raw.decode("utf-8", "replace"))
        except json.JSONDecodeError as exc:
            yield ParsedError(reason="invalid_json", raw_fragment=raw[:400].decode("utf-8","replace"),
                              detail={"error": str(exc)})
            return
        for rec in (records if isinstance(records, list) else [records]):
            yield ParsedEvent(self._new_event(
                event_time=rec.get("ts", ""),
                severity="medium",
                title=rec.get("name") or "My Alert",
                host=rec.get("host"), user=rec.get("user"), src_ip=rec.get("ip"),
                event_id=str(rec.get("id") or ""),
                vendor="my_vendor", product="my_product",
                parser_confidence=0.9,
                raw_event=json.dumps(rec)[:8000],
                extracted_fields={k: v for k, v in rec.items() if not isinstance(v, (dict, list))},
            ))
```

Notes:
- Use `self._new_event(...)` — it pre-stamps `source_type/source_subtype/
  parser_name/parser_version`. Do **not** set `event_uid`/`ingest_time`/
  `entity_keys`/`correlation_keys`; `finalize()` (called by the pipeline) does.
- Only set fields you actually extracted; leave the rest at their defaults.

### 2. Register it
In `parsers/registry.py` → `build_default_registry()`, import and add
`MySourceParser()` to the tuple. That's the only wiring needed.

### 3. Add a fixture + test
Drop a representative payload in `sample-data/<source>/` and add
`tests/python/test_my_source.py` asserting the normalized fields and a failure
path (malformed input → `ParsedError`). Tests are pure (no DB):
`pytest tests/python`.

### 4. (Windows only) add a channel instead of a parser
For a new Windows channel, do **not** write a new parser — add one entry to
`CHANNEL_PROFILES` in `windows_channels.py` (product/subtype/category) and, if it
uses new EventData field names, extend `UNIVERSAL_FIELD_MAP`. The existing
`evtx_xml` parser picks it up automatically. This is also the seam for a future
dedicated Sysmon parser (register it in the registry; it can reuse the XML core).

### Checklist
- [ ] `match()` returns a sensible confidence (and `NO_MATCH` when unsure).
- [ ] Every record yields an event or a `ParsedError` (no silent loss).
- [ ] `raw_event` set; unknown fields in `extracted_fields`.
- [ ] Pivot-relevant data mapped to top-level `host/user/src_ip/event_id`.
- [ ] Fixture + success/failure tests added.
