"""Minimal ASN.1/BER decoder for SNMPv2c trap PDUs (stdlib only).

Decodes the wire bytes of an SNMP v2c trap (community-based) into the decoded-trap
JSON shape that the `snmp_trap_v2c` parser in python-ingest already understands:

    {"version": "2c", "community": "...", "trap_oid": "...", "uptime": <int>,
     "agent_addr": "<peer ip>", "received_at": "<iso>", "varbinds": [{oid,value}]}

Supports SNMPv1 traps (version 0, PDU tag 0xA4) and SNMPv2c traps (version 1, PDU
tag 0xA7), normalized to the same decoded-trap JSON. SNMPv3 (version 3) is rejected
safely with a clear error — it requires USM auth/priv key handling which is out of
scope for this dependency-light collector (no pysnmp). Nothing is guessed.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

# Tags we decode.
_INTEGER = 0x02
_OCTET_STRING = 0x04
_NULL = 0x05
_OID = 0x06
_SEQUENCE = 0x30
_IPADDRESS = 0x40      # APPLICATION 0
_COUNTER32 = 0x41
_GAUGE32 = 0x42
_TIMETICKS = 0x43
_OPAQUE = 0x44
_COUNTER64 = 0x46
_TRAP_V1 = 0xA4        # context-constructed [4] — SNMPv1 Trap-PDU
_TRAP_V2 = 0xA7        # context-constructed [7] — SNMPv2-Trap-PDU

# Well-known varbind OIDs present in every v2c trap.
_SYSUPTIME_0 = "1.3.6.1.2.1.1.3.0"
_SNMPTRAPOID_0 = "1.3.6.1.6.3.1.1.4.1.0"

# RFC 3418 generic-trap number -> snmpTraps OID (used to normalize v1 generic traps).
_GENERIC_TRAP_OID = {
    0: "1.3.6.1.6.3.1.1.5.1",   # coldStart
    1: "1.3.6.1.6.3.1.1.5.2",   # warmStart
    2: "1.3.6.1.6.3.1.1.5.3",   # linkDown
    3: "1.3.6.1.6.3.1.1.5.4",   # linkUp
    4: "1.3.6.1.6.3.1.1.5.5",   # authenticationFailure
    5: "1.3.6.1.6.3.1.1.5.6",   # egpNeighborLoss
}


class BerError(ValueError):
    """Malformed or unsupported BER/SNMP input."""


def _read_len(data: bytes, i: int) -> Tuple[int, int]:
    if i >= len(data):
        raise BerError("truncated length")
    b = data[i]; i += 1
    if b < 0x80:
        return b, i
    n = b & 0x7F
    if n == 0 or i + n > len(data):
        raise BerError("bad long-form length")
    return int.from_bytes(data[i:i + n], "big"), i + n


def _read_tlv(data: bytes, i: int) -> Tuple[int, bytes, int]:
    if i >= len(data):
        raise BerError("truncated tag")
    tag = data[i]; i += 1
    length, i = _read_len(data, i)
    if i + length > len(data):
        raise BerError("value overruns buffer")
    return tag, data[i:i + length], i + length


def _decode_oid(b: bytes) -> str:
    if not b:
        return ""
    first = b[0]
    parts: List[int] = [first // 40, first % 40]
    val = 0
    for byte in b[1:]:
        val = (val << 7) | (byte & 0x7F)
        if not (byte & 0x80):
            parts.append(val)
            val = 0
    return ".".join(str(p) for p in parts)


def _decode_int(b: bytes) -> int:
    return int.from_bytes(b, "big", signed=True) if b else 0


def _decode_value(tag: int, b: bytes) -> Any:
    if tag == _INTEGER:
        return _decode_int(b)
    if tag in (_COUNTER32, _GAUGE32, _TIMETICKS, _COUNTER64):
        return int.from_bytes(b, "big") if b else 0
    if tag == _OCTET_STRING or tag == _OPAQUE:
        return b.decode("utf-8", "replace")
    if tag == _OID:
        return _decode_oid(b)
    if tag == _IPADDRESS:
        return ".".join(str(x) for x in b)
    if tag == _NULL:
        return None
    return b.hex()


def _read_varbinds(vbl: bytes) -> List[Dict]:
    varbinds: List[Dict] = []
    k = 0
    while k < len(vbl):
        _vbtag, vb, k = _read_tlv(vbl, k)
        m = 0
        _t_oid, oid_b, m = _read_tlv(vb, m)
        val_tag, val_b, m = _read_tlv(vb, m)
        varbinds.append({"oid": _decode_oid(oid_b), "value": _decode_value(val_tag, val_b)})
    return varbinds


def decode_trap(packet: bytes, peer_ip: str = None) -> Dict:
    """Decode an SNMP trap into decoded-trap JSON. Supports SNMPv1 (version 0) and
    SNMPv2c (version 1). SNMPv3 (version 3) is rejected safely — it requires USM
    auth/priv which this dependency-light collector does not implement. Raises
    BerError on malformed input or an unsupported version/PDU."""
    tag, msg, _ = _read_tlv(packet, 0)
    if tag != _SEQUENCE:
        raise BerError("outer object is not a SEQUENCE")

    i = 0
    t, ver_b, i = _read_tlv(msg, i)
    if t != _INTEGER:
        raise BerError("missing version")
    version = _decode_int(ver_b)
    if version == 3:
        raise BerError("SNMPv3 not supported: requires USM auth/priv (use v2c or v1)")
    if version not in (0, 1):
        raise BerError(f"unsupported SNMP version {version}")

    t, comm_b, i = _read_tlv(msg, i)
    community = comm_b.decode("utf-8", "replace")
    pdu_tag, pdu, i = _read_tlv(msg, i)

    if version == 1:
        return _decode_v2c(pdu_tag, pdu, community, peer_ip)
    return _decode_v1(pdu_tag, pdu, community, peer_ip)


def _decode_v2c(pdu_tag: int, pdu: bytes, community: str, peer_ip) -> Dict:
    if pdu_tag != _TRAP_V2:
        raise BerError(f"not a v2c trap PDU (tag 0x{pdu_tag:02x})")
    j = 0
    for _field in ("request-id", "error-status", "error-index"):
        _t, _v, j = _read_tlv(pdu, j)
    _t, vbl, _j = _read_tlv(pdu, j)
    varbinds = _read_varbinds(vbl)
    uptime = trap_oid = None
    for vb in varbinds:
        if vb["oid"] == _SYSUPTIME_0:
            uptime = vb["value"]
        elif vb["oid"] == _SNMPTRAPOID_0:
            trap_oid = vb["value"]
    return {"version": "2c", "community": community, "trap_oid": trap_oid, "uptime": uptime,
            "agent_addr": peer_ip, "received_at": datetime.now(timezone.utc).isoformat(),
            "varbinds": varbinds}


def _decode_v1(pdu_tag: int, pdu: bytes, community: str, peer_ip) -> Dict:
    """SNMPv1 Trap-PDU: enterprise OID, agent-addr, generic-trap, specific-trap,
    time-stamp, then variable-bindings. Normalized to the same shape as v2c —
    generic traps map to the snmpTraps OIDs; enterpriseSpecific (6) maps to
    <enterprise>.0.<specific> per RFC 2576."""
    if pdu_tag != _TRAP_V1:
        raise BerError(f"not a v1 trap PDU (tag 0x{pdu_tag:02x})")
    j = 0
    _t, ent_b, j = _read_tlv(pdu, j)          # enterprise OID
    _t, agent_b, j = _read_tlv(pdu, j)        # agent-addr (IpAddress)
    _t, generic_b, j = _read_tlv(pdu, j)      # generic-trap INTEGER
    _t, specific_b, j = _read_tlv(pdu, j)     # specific-trap INTEGER
    _t, ts_b, j = _read_tlv(pdu, j)           # time-stamp TimeTicks
    _t, vbl, _j = _read_tlv(pdu, j)           # variable-bindings
    enterprise = _decode_oid(ent_b)
    generic = _decode_int(generic_b)
    specific = _decode_int(specific_b)
    agent_addr = ".".join(str(x) for x in agent_b) if len(agent_b) == 4 else (peer_ip or None)
    if generic == 6:                          # enterpriseSpecific
        trap_oid = f"{enterprise}.0.{specific}"
    else:
        trap_oid = _GENERIC_TRAP_OID.get(generic)
    return {"version": "1", "community": community, "trap_oid": trap_oid,
            "enterprise_oid": enterprise, "uptime": int.from_bytes(ts_b, "big") if ts_b else 0,
            "agent_addr": agent_addr, "received_at": datetime.now(timezone.utc).isoformat(),
            "varbinds": _read_varbinds(vbl)}
