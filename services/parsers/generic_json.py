"""Generic JSON file-import parser.

For uploaded JSON files: either a JSON array of event objects, or newline-
delimited JSON (one object per line, aka JSONL). Reuses the same field-mapping
logic as the webhook parser but is classified as a file_import source.
"""
from __future__ import annotations

import json
from typing import Dict, Iterator, Optional

from .base import BaseParser, MatchResult, NO_MATCH, ParsedError, ParsedEvent, ParseOutcome
from .webhook_json import WebhookJsonParser


class GenericJsonParser(BaseParser):
    name = "generic_json"
    version = "1.0.0"
    source_type = "file_import"
    source_subtype = "generic_json"
    payload_formats = ("json", "jsonl", "generic_json")

    def __init__(self) -> None:
        self._mapper = WebhookJsonParser()

    def match(self, filename: str, head: bytes, meta: Optional[Dict] = None) -> MatchResult:
        name = (filename or "").lower()
        text = head.decode("utf-8", "replace").lstrip()[:200]
        if name.endswith((".json", ".jsonl", ".ndjson")):
            return MatchResult(0.7, "json", "json file by extension")
        if text.startswith("{") or text.startswith("["):
            return MatchResult(0.55, "json", "json content")
        return NO_MATCH

    def parse(self, raw: bytes, meta: Optional[Dict] = None) -> Iterator[ParseOutcome]:
        text = raw.decode("utf-8", "replace").strip()
        if not text:
            yield ParsedError(reason="empty_file", raw_fragment="")
            return

        # Try a single JSON document (object or array) first.
        try:
            doc = json.loads(text)
            records = doc if isinstance(doc, list) else [doc]
        except json.JSONDecodeError:
            # Fall back to JSONL.
            records = None

        if records is not None:
            for idx, rec in enumerate(records):
                yield from self._emit(rec, idx, meta)
            return

        for idx, line in enumerate(text.splitlines()):
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError as exc:
                yield ParsedError(reason="invalid_jsonl_line", raw_fragment=line[:400],
                                  record_index=idx, detail={"error": str(exc)})
                continue
            yield from self._emit(rec, idx, meta)

    def _emit(self, rec, idx, meta) -> Iterator[ParseOutcome]:
        if not isinstance(rec, dict):
            yield ParsedError(reason="not_an_object", raw_fragment=json.dumps(rec)[:400], record_index=idx)
            return
        ev = self._mapper._map(rec, meta or {})
        # Re-stamp as a file_import source rather than a webhook.
        ev.source_type = self.source_type
        ev.source_subtype = self.source_subtype
        ev.parser_name = self.name
        ev.parser_version = self.version
        yield ParsedEvent(ev)
