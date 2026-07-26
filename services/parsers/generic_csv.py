"""Generic CSV file-import parser.

Header-driven: the first row names the columns, and columns are matched to
canonical fields by common aliases (case-insensitive). Every non-canonical
column is preserved in extracted_fields. A row that can't be read yields a
ParsedError rather than being skipped.
"""
from __future__ import annotations

import csv
import io
import json
from typing import Dict, Iterator, Optional

from .base import BaseParser, MatchResult, NO_MATCH, ParsedError, ParsedEvent, ParseOutcome
from .webhook_json import _norm_severity, _norm_time

_COLUMN_ALIASES = {
    "event_time": {"event_time", "timestamp", "time", "date", "datetime"},
    "severity": {"severity", "level", "priority"},
    "category": {"category", "type", "class"},
    "title": {"title", "name", "event", "signature"},
    "message": {"message", "description", "detail"},
    "host": {"host", "hostname", "computer", "device"},
    "user": {"user", "username", "account"},
    "src_ip": {"src_ip", "source_ip", "ip", "srcip"},
    "dst_ip": {"dst_ip", "dest_ip", "destination_ip"},
    "event_id": {"event_id", "eventid", "id"},
}


def _resolve_columns(header):
    mapping = {}
    for i, col in enumerate(header):
        key = (col or "").strip().lower()
        for canon, aliases in _COLUMN_ALIASES.items():
            if key in aliases:
                mapping[canon] = i
                break
    return mapping


class GenericCsvParser(BaseParser):
    name = "generic_csv"
    version = "1.0.0"
    source_type = "file_import"
    source_subtype = "generic_csv"
    payload_formats = ("csv", "generic_csv")

    def match(self, filename: str, head: bytes, meta: Optional[Dict] = None) -> MatchResult:
        name = (filename or "").lower()
        lines = head.decode("utf-8", "replace").splitlines()
        first = lines[0] if lines else ""
        if name.endswith(".csv"):
            return MatchResult(0.8, "csv", "csv by extension")
        if "," in first and not first.lstrip().startswith(("{", "[", "<")):
            return MatchResult(0.4, "csv", "comma-delimited header")
        return NO_MATCH

    def parse(self, raw: bytes, meta: Optional[Dict] = None) -> Iterator[ParseOutcome]:
        text = raw.decode("utf-8", "replace")
        reader = csv.reader(io.StringIO(text))
        try:
            header = next(reader)
        except StopIteration:
            yield ParsedError(reason="empty_file", raw_fragment="")
            return
        colmap = _resolve_columns(header)

        for idx, row in enumerate(reader):
            if not any(cell.strip() for cell in row):
                continue
            try:
                yield ParsedEvent(self._map(header, colmap, row))
            except Exception as exc:
                yield ParsedError(reason="row_parse_failed", raw_fragment=",".join(row)[:400],
                                  record_index=idx, detail={"error": str(exc)})

    def _map(self, header, colmap, row):
        def val(canon):
            i = colmap.get(canon)
            return row[i].strip() if i is not None and i < len(row) and row[i].strip() else None

        full = {header[i]: row[i] for i in range(min(len(header), len(row)))}
        return self._new_event(
            event_time=_norm_time(val("event_time")),
            severity=_norm_severity(val("severity")),
            category=val("category") or "Imported",
            title=val("title") or "CSV Event",
            message=val("message"),
            host=val("host"),
            user=val("user"),
            src_ip=val("src_ip"),
            dst_ip=val("dst_ip"),
            event_id=val("event_id"),
            product="generic_csv",
            parser_confidence=0.7,
            raw_event=json.dumps(full)[:8000],
            extracted_fields=full,
        )
