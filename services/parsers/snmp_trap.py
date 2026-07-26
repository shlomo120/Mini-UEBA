"""SNMP trap parser.

Live BER/ASN.1 decoding of UDP traps belongs in collector-snmp and is deferred;
this parser consumes an already-decoded trap as JSON (the shape collector-snmp
forwards) and normalizes the full set of trap facts:
  trap_oid, enterprise_oid, agent_address, source host, varbinds, message
  summary, and an inferred severity.

Accepted input (single object or list):
  {
    "version": "2c", "community": "public",
    "trap_oid": "1.3.6.1.6.3.1.1.5.4",            # snmpTrapOID (v2c)
    "enterprise_oid": "1.3.6.1.4.1.9.9.41.2",     # v1 enterprise / vendor root
    "agent_addr": "10.0.0.9", "agent_hostname": "switch-core-01",
    "uptime": 8837201, "received_at": "2026-07-21T22:17:30Z",
    "varbinds": [{"oid": "...", "value": "..."}]
  }
"""
from __future__ import annotations

import json
from typing import Dict, Iterator, List, Optional

from .base import BaseParser, MatchResult, NO_MATCH, ParsedError, ParsedEvent, ParseOutcome

# Well-known generic-trap OIDs (RFC 3418) -> (title, severity).
_WELL_KNOWN = {
    "1.3.6.1.6.3.1.1.5.1": ("coldStart", "medium"),
    "1.3.6.1.6.3.1.1.5.2": ("warmStart", "low"),
    "1.3.6.1.6.3.1.1.5.3": ("linkDown", "high"),
    "1.3.6.1.6.3.1.1.5.4": ("linkUp", "info"),
    "1.3.6.1.6.3.1.1.5.5": ("authenticationFailure", "high"),
    "1.3.6.1.6.3.1.1.5.6": ("egpNeighborLoss", "medium"),
}

# Keyword-based severity inference from varbind values, when the OID is unknown.
_SEV_KEYWORDS = [
    (("fail", "error", "down", "critical", "denied", "unauthor"), "high"),
    (("warn", "degraded", "retry"), "medium"),
    (("change", "config", "restart", "reboot"), "medium"),
    (("up", "ok", "normal", "cleared", "success"), "info"),
]


def _infer_severity(trap_oid: Optional[str], varbind_values: List[str]) -> str:
    if trap_oid and trap_oid in _WELL_KNOWN:
        return _WELL_KNOWN[trap_oid][1]
    blob = " ".join(varbind_values).lower()
    for words, sev in _SEV_KEYWORDS:
        if any(w in blob for w in words):
            return sev
    return "low"


class SnmpTrapParser(BaseParser):
    name = "snmp_trap_v2c"
    version = "1.0.0"
    source_type = "snmp"
    source_subtype = "snmp_trap_v2c"
    payload_formats = ("snmp", "snmp_trap", "snmp_json")

    def match(self, filename: str, head: bytes, meta: Optional[Dict] = None) -> MatchResult:
        name = (filename or "").lower()
        text = head.decode("utf-8", "replace")[:2000]
        looks_trap = '"varbinds"' in text or '"trap_oid"' in text or '"enterprise_oid"' in text
        if looks_trap:
            return MatchResult(0.9, "snmp_json", "decoded snmp trap json")
        if name.endswith((".snmp", ".trap")):
            return MatchResult(0.6, "snmp_json", "snmp file by extension")
        return NO_MATCH

    def parse(self, raw: bytes, meta: Optional[Dict] = None) -> Iterator[ParseOutcome]:
        text = raw.decode("utf-8", "replace").strip()
        try:
            doc = json.loads(text)
        except json.JSONDecodeError as exc:
            yield ParsedError(reason="invalid_snmp_json", raw_fragment=text[:400], detail={"error": str(exc)})
            return
        traps = doc if isinstance(doc, list) else [doc]
        for idx, trap in enumerate(traps):
            if not isinstance(trap, dict):
                yield ParsedError(reason="not_an_object", raw_fragment=json.dumps(trap)[:400], record_index=idx)
                continue
            yield ParsedEvent(self._map(trap, meta or {}))

    def _map(self, trap: Dict, meta: Dict):
        varbinds = trap.get("varbinds", []) or []
        vb_map = {str(v.get("oid")): v.get("value") for v in varbinds if isinstance(v, dict)}
        vb_values = [str(v) for v in vb_map.values()]
        trap_oid = trap.get("trap_oid")
        enterprise_oid = trap.get("enterprise_oid")
        agent_addr = trap.get("agent_addr") or meta.get("peer_ip")

        title = None
        if trap_oid and trap_oid in _WELL_KNOWN:
            title = _WELL_KNOWN[trap_oid][0]
        title = title or trap_oid or enterprise_oid or "SNMP Trap"
        severity = _infer_severity(trap_oid, vb_values)

        summary = "; ".join(f"{k}={v}" for k, v in vb_map.items()) or title

        return self._new_event(
            event_time=trap.get("received_at", "") or "",
            severity=severity,
            category="SNMP Trap",
            title=str(title),
            message=summary[:4000],
            host=trap.get("agent_hostname") or None,
            src_ip=agent_addr,
            event_id=trap_oid or enterprise_oid or None,
            provider=trap.get("community") or None,
            vendor="generic",
            product="generic_snmp_trap",
            parser_confidence=0.85 if varbinds else 0.6,
            raw_event=json.dumps(trap)[:8000],
            extracted_fields={
                "version": trap.get("version"),
                "community": trap.get("community"),
                "trap_oid": trap_oid,
                "enterprise_oid": enterprise_oid,
                "agent_address": agent_addr,
                "uptime": trap.get("uptime"),
                "varbinds": vb_map,
            },
        )
