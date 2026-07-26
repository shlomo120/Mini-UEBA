"""Windows EVTX XML parser — port of index.html's parseEventNode(),
extractUserFromNode() and cleanUsername(), generalized to be CHANNEL-AWARE.

Handles Event Viewer "Save All Events As XML" output: a stream of <Event>
elements (optionally wrapped in <Events>). One parser normalizes Security,
System, PowerShell/Operational, and Sysmon/Operational — the per-channel
taxonomy and field names live in windows_channels.py, not in branching code
here. Each <Event> that fails to parse yields a ParsedError for that node; the
rest continue — no batch is lost to one bad record.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Dict, Iterator, List, Optional

from services.common.canonical import CanonicalEvent

from .base import BaseParser, MatchResult, NO_MATCH, ParsedError, ParsedEvent, ParseOutcome
from .event_catalog import EVENT_DICTIONARY, get_event_info
from .windows_channels import LEVEL_SEVERITY, profile_for, resolve_field

_USER_FIELDS = [
    "TargetUserName", "SubjectUserName", "AccountName", "MemberName",
    "NewTargetUserName", "OldTargetUserName", "UserId", "Principal",
    "UserName", "User", "ClientUserName", "RunAs", "InitiatedBy",
]

_DOMAIN_USER_RE = re.compile(r"^[a-zA-Z0-9._-]+\\[a-zA-Z0-9._-]+$")
_EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _find(elem: ET.Element, name: str) -> Optional[ET.Element]:
    for child in elem.iter():
        if _local(child.tag) == name:
            return child
    return None


def _data_by_name(elem: ET.Element) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for child in elem.iter():
        if _local(child.tag) == "Data":
            name = child.get("Name")
            if name:
                out[name] = (child.text or "").strip()
    return out


def parse_win_time(raw: str) -> Optional[str]:
    if not raw:
        return None
    s = raw.strip().replace("Z", "+00:00")
    # Truncate over-long fractional seconds (Windows emits 7 digits).
    m = re.match(r"^(.*\.\d{6})\d*(\+\d{2}:\d{2})?$", s)
    if m:
        s = m.group(1) + (m.group(2) or "+00:00")
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat()
    except ValueError:
        return None


def clean_username(raw: str) -> str:
    if not raw or raw in ("-", ""):
        return "SYSTEM"
    if raw.endswith("$"):
        return raw + " (machine)"
    if "\\" in raw:
        return raw.split("\\", 1)[1]
    return raw


def extract_user(event: ET.Element) -> str:
    data = _collect_data_elements(event)

    # Pass 1: prefer real (non-SYSTEM, non-machine) accounts.
    for field in _USER_FIELDS:
        for name, val in data:
            if name == field and val and val != "-" and not val.startswith("S-1-5-18") \
                    and val != "SYSTEM" and not val.endswith("$"):
                return val
    # Pass 2: accept SYSTEM / machine accounts.
    for field in ("TargetUserName", "SubjectUserName", "AccountName"):
        for name, val in data:
            if name == field and val and val != "-":
                return val
    # UserData element (non-Security events) — parity with legacy extractUserFromNode.
    userdata = _find(event, "UserData")
    if userdata is not None:
        for el in userdata.iter():
            tag = _local(el.tag).lower()
            if "user" in tag or "account" in tag or "subject" in tag:
                val = (el.text or "").strip()
                if val and val != "-":
                    return val
    # System > Security UserID attribute (SID fallback) — legacy parity: e.g.
    # PowerShell/Operational 4104 carries the actor only as this SID.
    sec = _find(event, "Security")
    if sec is not None:
        uid = sec.get("UserID")
        if uid and uid != "S-1-5-18":
            return uid
    # Domain\user or email pattern anywhere.
    for _, val in data:
        if _DOMAIN_USER_RE.match(val) or _EMAIL_RE.match(val):
            return val
    return "SYSTEM"


def _collect_data_elements(event: ET.Element) -> List[tuple]:
    out = []
    for child in event.iter():
        if _local(child.tag) == "Data":
            out.append((child.get("Name") or "", (child.text or "").strip()))
    return out


class WindowsEvtxXmlParser(BaseParser):
    name = "evtx_xml"
    version = "1.1.0"
    source_type = "file_import"
    source_subtype = "windows_evtx"   # refined per-channel at parse time
    payload_formats = ("xml", "evtx_xml")

    def match(self, filename: str, head: bytes, meta: Optional[Dict] = None) -> MatchResult:
        name = (filename or "").lower()
        text = head.decode("utf-8", "replace")[:2000]
        if "<Objs" in text:
            return NO_MATCH  # that's CLIXML, handled by WindowsClixmlParser
        evtx = "schemas.microsoft.com/win/2004/08/events" in text or "<Event" in text
        if not evtx:
            return NO_MATCH
        if name.endswith((".evtx", ".xml")):
            return MatchResult(0.95, "xml", "windows evtx xml (extension + content)")
        if "<System" in text:
            return MatchResult(0.85, "xml", "windows evtx xml (content)")
        return MatchResult(0.6, "xml", "xml containing Event nodes")

    def parse(self, raw: bytes, meta: Optional[Dict] = None) -> Iterator[ParseOutcome]:
        text = raw.decode("utf-8", "replace").lstrip("﻿").strip()
        # Wrap bare concatenated <Event> streams in a root so ET can read them.
        if not text.startswith("<Events") and text.count("<Event") > 1 \
                and not text.startswith("<?xml") and "<Events>" not in text:
            text = f"<Events>{text}</Events>"
        try:
            root = ET.fromstring(text)
        except ET.ParseError as exc:
            yield ParsedError(reason="invalid_xml", raw_fragment=text[:400], detail={"error": str(exc)})
            return

        events = [root] if _local(root.tag) == "Event" else \
            [e for e in root.iter() if _local(e.tag) == "Event"]
        if not events:
            yield ParsedError(reason="no_event_nodes", raw_fragment=text[:400])
            return

        for idx, node in enumerate(events):
            try:
                yield ParsedEvent(self._parse_node(node))
            except Exception as exc:  # one bad node must not kill the batch
                frag = ET.tostring(node, encoding="unicode")[:400]
                yield ParsedError(reason="node_parse_failed", raw_fragment=frag,
                                  record_index=idx, detail={"error": str(exc)})

    def _parse_node(self, node: ET.Element) -> CanonicalEvent:
        eid_el = _find(node, "EventID")
        eid = int((eid_el.text or "0").strip()) if eid_el is not None and (eid_el.text or "").strip().isdigit() else 0
        tc = _find(node, "TimeCreated")
        event_time = parse_win_time(tc.get("SystemTime") if tc is not None else "")
        data = _data_by_name(node)

        comp = _find(node, "Computer")
        chan_el = _find(node, "Channel")
        prov = _find(node, "Provider")
        rec = _find(node, "EventRecordID")
        lvl = _find(node, "Level")

        channel = (chan_el.text or "").strip() if chan_el is not None else ""
        profile = profile_for(channel)
        info = get_event_info(eid)

        # Classification: the ported catalog wins for known Windows Security IDs
        # (parity); otherwise use the channel's default category and derive
        # severity from the System <Level> (System/PowerShell/Sysmon events).
        if eid in EVENT_DICTIONARY:
            title, category, severity = info["title"], info["category"], info["severity"]
        else:
            title = info["title"]
            category = profile.default_category
            level = (lvl.text or "").strip() if lvl is not None else ""
            severity = LEVEL_SEVERITY.get(level, "info")

        # Prefer a direct 'User' field (Sysmon) over the heuristic extraction;
        # clean either form the same way (strip domain, tag machine accounts).
        user = clean_username(resolve_field(data, "user_direct") or extract_user(node))

        ev = self._new_event(
            windows_event_id=eid,
            event_id=str(eid),
            event_time=event_time or "",
            host=(comp.text or "").strip() if comp is not None else None,
            user=user,
            target_user=resolve_field(data, "target_user"),
            src_ip=resolve_field(data, "src_ip"),
            dst_ip=resolve_field(data, "dst_ip"),
            logon_type=resolve_field(data, "logon_type"),
            auth_package=resolve_field(data, "auth_package"),
            process_name=resolve_field(data, "process_name"),
            command_line=resolve_field(data, "command_line"),
            channel=channel or info["channel"],
            provider=prov.get("Name") if prov is not None else None,
            title=title,
            category=category,
            severity=severity,
            vendor="microsoft",
            product=profile.product,
            source_subtype=profile.source_subtype,
            parser_confidence=1.0,
            raw_event=ET.tostring(node, encoding="unicode")[:8000],
            extracted_fields=self._extracted(data, rec),
        )
        ev.message = self._summary(ev, data)
        return ev

    @staticmethod
    def _extracted(data: Dict[str, str], rec) -> Dict[str, str]:
        out = dict(data)
        out["EventRecordID"] = (rec.text or "").strip() if rec is not None else ""
        # NOTABLE_FIELDS (ServiceName/TaskName/ScriptBlockText/...) are already in
        # `data`; listing them here documents the investigation-relevant set.
        return out

    @staticmethod
    def _summary(ev: CanonicalEvent, data: Dict[str, str]) -> str:
        bits = [ev.title or ""]
        if ev.user and ev.user != "SYSTEM":
            bits.append(f"Account: {ev.user}")
        if ev.target_user:
            bits.append(f"Target: {ev.target_user}")
        if ev.logon_type:
            bits.append(f"Logon Type: {ev.logon_type}")
        if ev.process_name:
            bits.append(f"Process: {ev.process_name}")
        if ev.command_line:
            bits.append(f"Cmd: {ev.command_line[:160]}")
        if data.get("ServiceName"):
            bits.append(f"Service: {data['ServiceName']}")
        if data.get("TaskName"):
            bits.append(f"Task: {data['TaskName']}")
        if ev.src_ip:
            bits.append(f"Source: {ev.src_ip}")
        if ev.dst_ip:
            bits.append(f"Dest: {ev.dst_ip}")
        return " | ".join(b for b in bits if b)
