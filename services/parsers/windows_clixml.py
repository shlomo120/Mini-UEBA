"""Windows PowerShell CLIXML parser — port of index.html's parseClixml(),
decodeClixml(), parseEventMessage(), clixmlUser() and clixmlTargetUser().

CLIXML is what `Get-WinEvent ... | Export-Clixml` produces: an <Objs> document
whose objects carry the human-readable Message text, which we re-parse into
section -> key -> value structure to recover the same fields the current tool
extracts.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from typing import Dict, Iterator, Optional

from services.common.canonical import CanonicalEvent

from .base import BaseParser, MatchResult, NO_MATCH, ParsedError, ParsedEvent, ParseOutcome
from .event_catalog import get_event_info
from .windows_xml import parse_win_time

_HEADER_RE = re.compile(r"^[A-Za-z][^\n:]{2,60}:\s*$")
_KV_RE = re.compile(r"^[\t ]+([^\t:\n]{1,60}):\t+(.*\S.*)$")
_XREF_RE = re.compile(r"_x([0-9A-Fa-f]{4})_")


def decode_clixml(s: str) -> str:
    s = s.replace("_x000D_", "\r").replace("_x000A_", "\n").replace("_x0009_", "\t")
    return _XREF_RE.sub(lambda m: chr(int(m.group(1), 16)), s)


def parse_event_message(msg: str) -> Dict[str, Dict[str, str]]:
    """Return {'_sections': {section: {k: v}}, '_flat': {k: v}}."""
    sections: Dict[str, Dict[str, str]] = {}
    flat: Dict[str, str] = {}
    if not msg:
        return {"_sections": sections, "_flat": flat}
    section = "__top__"
    for line in re.split(r"[\r\n]+", msg):
        if _HEADER_RE.match(line):
            section = line.strip().rstrip(":")
            sections.setdefault(section, {})
            continue
        m = _KV_RE.match(line)
        if m:
            k, v = m.group(1).strip(), m.group(2).strip()
            if v and v not in ("-", "NULL SID") and not v.startswith("%%"):
                sections.setdefault(section, {})[k] = v
                flat.setdefault(k, v)
    return {"_sections": sections, "_flat": flat}


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def clixml_user(eid: int, parsed) -> str:
    s = parsed["_sections"]
    flat = parsed["_flat"]
    if eid in (4624, 4634, 4647):
        return (s.get("New Logon", {}).get("Account Name") or flat.get("Account Name") or "")
    if eid == 4625:
        return (s.get("Account For Which Logon Failed", {}).get("Account Name") or flat.get("Account Name") or "")
    if eid == 4688:
        return (s.get("Creator Subject", {}).get("Account Name") or flat.get("Account Name") or "")
    return (s.get("Subject", {}).get("Account Name") or flat.get("Account Name") or "")


def clixml_target_user(eid: int, parsed) -> str:
    s = parsed["_sections"]
    flat = parsed["_flat"]
    if eid in (4724, 4723, 4720, 4722, 4725, 4726):
        acct = s.get("Target Account") or s.get("Account That Was Changed") or {}
        return acct.get("Account Name") or flat.get("Account Name") or ""
    if eid in (4728, 4732, 4756):
        return s.get("Member", {}).get("Account Name") or ""
    return s.get("Target Account", {}).get("Account Name") or ""


class WindowsClixmlParser(BaseParser):
    name = "clixml"
    version = "1.0.0"
    source_type = "file_import"
    source_subtype = "windows_powershell_clixml"
    payload_formats = ("clixml",)

    def match(self, filename: str, head: bytes, meta: Optional[Dict] = None) -> MatchResult:
        name = (filename or "").lower()
        text = head.decode("utf-8", "replace")[:2000]
        if "<Objs" in text and ("powershell/2004/04" in text or name.endswith(".clixml")):
            return MatchResult(0.97, "clixml", "powershell clixml export")
        if name.endswith(".clixml"):
            return MatchResult(0.8, "clixml", "clixml by extension")
        return NO_MATCH

    def parse(self, raw: bytes, meta: Optional[Dict] = None) -> Iterator[ParseOutcome]:
        text = raw.decode("utf-8", "replace").lstrip("﻿").strip()
        try:
            root = ET.fromstring(text)
        except ET.ParseError as exc:
            yield ParsedError(reason="invalid_xml", raw_fragment=text[:400], detail={"error": str(exc)})
            return

        objs = [e for e in root.iter() if _local(e.tag) == "Obj"]
        if not objs:
            yield ParsedError(reason="no_obj_nodes", raw_fragment=text[:400])
            return

        for idx, obj in enumerate(objs):
            try:
                ev = self._parse_obj(obj)
                if ev is None:
                    continue  # nested/non-event Obj (Properties list, Bookmark)
                yield ParsedEvent(ev)
            except Exception as exc:
                frag = ET.tostring(obj, encoding="unicode")[:400]
                yield ParsedError(reason="obj_parse_failed", raw_fragment=frag,
                                  record_index=idx, detail={"error": str(exc)})

    def _parse_obj(self, obj: ET.Element) -> Optional[CanonicalEvent]:
        props: Dict[str, str] = {}
        for child in obj:
            if _local(child.tag) == "Props":
                for p in child:
                    n = p.get("N")
                    if n and _local(p.tag) != "Obj":
                        props[n] = (p.text or "").strip()
        if not props.get("Id"):
            return None

        message = ""
        for child in obj:
            if _local(child.tag) == "MS":
                for s in child:
                    if _local(s.tag) == "S" and s.get("N") == "Message":
                        message = decode_clixml(s.text or "")
        parsed = parse_event_message(message)
        s = parsed["_sections"]
        flat = parsed["_flat"]
        eid = int(props["Id"]) if props["Id"].isdigit() else 0
        info = get_event_info(eid)

        ev = self._new_event(
            windows_event_id=eid,
            event_id=str(eid),
            event_time=parse_win_time(props.get("TimeCreated", "")) or "",
            host=props.get("MachineName") or None,
            user=clixml_user(eid, parsed) or None,
            target_user=clixml_target_user(eid, parsed) or None,
            src_ip=(s.get("Network Information", {}).get("Source Network Address")
                    or flat.get("Source Network Address") or flat.get("Network Address") or None),
            logon_type=(s.get("Logon Information", {}).get("Logon Type") or flat.get("Logon Type") or None),
            auth_package=(s.get("Detailed Authentication Information", {}).get("Authentication Package")
                          or flat.get("Authentication Package") or None),
            channel=props.get("LogName") or info["channel"],
            title=info["title"],
            category=info["category"],
            severity=info["severity"],
            message=message[:4000] or None,
            vendor="microsoft",
            product="windows_powershell",
            parser_confidence=0.95,
            raw_event=message[:8000] or ET.tostring(obj, encoding="unicode")[:8000],
            extracted_fields={**flat},
        )
        return ev
