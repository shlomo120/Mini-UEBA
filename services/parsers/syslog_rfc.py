"""Syslog parser — basic RFC5424 and RFC3164.

One raw payload = one syslog line (the collector forwards messages individually,
or a file-import can pass a whole file which we split on newlines). Severity maps
from the syslog PRI value to the canonical five-level scale. A line that matches
neither format is still preserved: it becomes an event with the raw text as the
message and parser_confidence lowered, rather than being dropped.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Dict, Iterator, Optional

from .base import BaseParser, MatchResult, NO_MATCH, ParsedEvent, ParseOutcome

# PRI = facility*8 + severity. Map syslog severity (0..7) -> canonical.
_SYSLOG_SEV = {
    0: "critical", 1: "critical", 2: "critical", 3: "high",
    4: "medium", 5: "low", 6: "info", 7: "info",
}

# RFC5424 structured-data: SD-ID + key="value" params, one or more [...] blocks.
_SD_PARAM_RE = re.compile(r'(\w+)="((?:[^"\\]|\\.)*)"')


def _facility(pri: str) -> Optional[int]:
    try:
        return int(pri) // 8
    except ValueError:
        return None


def _parse_structured_data(rest: str):
    """Split RFC5424 STRUCTURED-DATA from the trailing MSG.
    Returns (sd_dict, message). sd_dict maps SD-ID -> {param: value}."""
    rest = (rest or "").strip()
    if rest.startswith("-"):
        return {}, rest[1:].strip()
    if not rest.startswith("["):
        return {}, rest
    sd: Dict[str, Dict[str, str]] = {}
    idx = 0
    while idx < len(rest) and rest[idx] == "[":
        end = rest.find("]", idx)
        if end == -1:
            break
        block = rest[idx + 1:end]
        head, _, params = block.partition(" ")
        sd[head] = {m.group(1): m.group(2) for m in _SD_PARAM_RE.finditer(params)}
        idx = end + 1
    return sd, rest[idx:].strip()

_RFC5424_RE = re.compile(
    r"^<(?P<pri>\d{1,3})>(?P<ver>\d)\s+(?P<ts>\S+)\s+(?P<host>\S+)\s+"
    r"(?P<app>\S+)\s+(?P<procid>\S+)\s+(?P<msgid>\S+)\s+(?P<rest>.*)$",
    re.DOTALL,
)
_RFC3164_RE = re.compile(
    r"^<(?P<pri>\d{1,3})>(?P<ts>[A-Z][a-z]{2}\s+\d+\s+\d{2}:\d{2}:\d{2})\s+"
    r"(?P<host>\S+)\s+(?P<tag>[^:\[]+)(?:\[(?P<pid>\d+)\])?:?\s*(?P<msg>.*)$",
    re.DOTALL,
)
_IP_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")


def _sev_from_pri(pri: str) -> str:
    try:
        return _SYSLOG_SEV.get(int(pri) % 8, "info")
    except ValueError:
        return "info"


def _iso5424(ts: str) -> Optional[str]:
    if ts == "-":
        return None
    s = ts.replace("Z", "+00:00")
    s = re.sub(r"(\.\d{6})\d+", r"\1", s)
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat()
    except ValueError:
        return None


def _iso3164(ts: str) -> Optional[str]:
    try:
        dt = datetime.strptime(ts, "%b %d %H:%M:%S").replace(
            year=datetime.now(timezone.utc).year, tzinfo=timezone.utc
        )
        return dt.isoformat()
    except ValueError:
        return None


class SyslogParser(BaseParser):
    name = "syslog_rfc"
    version = "1.0.0"
    source_type = "syslog"
    source_subtype = "syslog_rfc5424"
    payload_formats = ("syslog", "syslog_rfc5424", "syslog_rfc3164")

    def match(self, filename: str, head: bytes, meta: Optional[Dict] = None) -> MatchResult:
        name = (filename or "").lower()
        lines = head.decode("utf-8", "replace").lstrip().splitlines()
        first = lines[0] if lines else ""
        if re.match(r"^<\d{1,3}>", first):
            return MatchResult(0.9, "syslog", "syslog PRI header")
        if name.endswith((".log", ".syslog")):
            return MatchResult(0.5, "syslog", "log file by extension")
        return NO_MATCH

    def parse(self, raw: bytes, meta: Optional[Dict] = None) -> Iterator[ParseOutcome]:
        text = raw.decode("utf-8", "replace")
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            yield ParsedEvent(self._parse_line(line, meta or {}))

    def _parse_line(self, line: str, meta: Dict):
        m5 = _RFC5424_RE.match(line)
        if m5:
            g = m5.groupdict()
            sd, msg = _parse_structured_data(g["rest"])
            ip = _IP_RE.search(msg or g["rest"] or "")
            fields = {k: v for k, v in g.items() if v and v != "-" and k != "rest"}
            fields["facility"] = _facility(g["pri"])
            fields["syslog_severity"] = int(g["pri"]) % 8
            if sd:
                fields["structured_data"] = sd
            return self._new_event(
                source_subtype="syslog_rfc5424",
                event_time=_iso5424(g["ts"]) or "",
                severity=_sev_from_pri(g["pri"]),
                host=None if g["host"] == "-" else g["host"],
                src_ip=ip.group(0) if ip else meta.get("peer_ip"),
                event_id=None if g["msgid"] == "-" else g["msgid"],
                provider=None if g["app"] == "-" else g["app"],
                title=None if g["app"] == "-" else g["app"],
                category="Syslog",
                message=(msg or g["rest"] or "").strip()[:4000],
                product="syslog",
                parser_confidence=1.0,
                raw_event=line[:8000],
                extracted_fields=fields,
            )
        m3 = _RFC3164_RE.match(line)
        if m3:
            g = m3.groupdict()
            ip = _IP_RE.search(g["msg"] or "")
            return self._new_event(
                source_subtype="syslog_rfc3164",
                event_time=_iso3164(g["ts"]) or "",
                severity=_sev_from_pri(g["pri"]),
                host=g["host"],
                src_ip=ip.group(0) if ip else meta.get("peer_ip"),
                provider=(g["tag"] or "").strip() or None,
                title=(g["tag"] or "").strip() or None,
                category="Syslog",
                message=(g["msg"] or "").strip()[:4000],
                product="syslog",
                parser_confidence=0.9,
                raw_event=line[:8000],
                extracted_fields={**{k: v for k, v in g.items() if v},
                                  "facility": _facility(g["pri"]),
                                  "syslog_severity": int(g["pri"]) % 8},
            )
        # Unparseable: preserve rather than drop (no silent loss).
        ip = _IP_RE.search(line)
        return self._new_event(
            source_subtype="syslog_raw",
            severity="info",
            src_ip=ip.group(0) if ip else meta.get("peer_ip"),
            host=meta.get("peer_host"),
            category="Syslog",
            message=line[:4000],
            product="syslog",
            parser_confidence=0.3,
            raw_event=line[:8000],
            extracted_fields={"unparsed": "true"},
        )
