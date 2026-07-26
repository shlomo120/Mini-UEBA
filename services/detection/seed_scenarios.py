"""Seeded detection scenarios.

Synthetic normalized events that each trigger a specific rule (plus a couple of
multi-rule "incident" scenarios for correlation demos). Used by tests and by the
`seed` helper to populate a dev environment with explainable, known-good
detections. Every event is a real CanonicalEvent, finalize()d so it has a
event_uid and pivot keys — exactly what the engine and correlation see.
"""
from __future__ import annotations

from typing import Dict, List

from services.common.canonical import CanonicalEvent

TENANT = "00000000-0000-0000-0000-000000000001"


def mk(
    at: str,
    eid: int = None,
    user: str = None,
    host: str = None,
    src_ip: str = None,
    dst_ip: str = None,
    logon_type: str = None,
    auth_package: str = None,
    target_user: str = None,
    source_type: str = "file_import",
    event_id: str = None,
    message: str = None,
    category: str = None,
    tags: List[str] = None,
    parser_confidence: float = 1.0,
    extracted: Dict = None,
) -> CanonicalEvent:
    ev = CanonicalEvent(
        source_type=source_type,
        source_subtype="windows_security_evtx" if source_type == "file_import" else source_type,
        vendor="microsoft" if source_type == "file_import" else "generic",
        product="windows_security" if source_type == "file_import" else source_type,
        parser_name="seed",
        parser_version="1.0.0",
        parser_confidence=parser_confidence,
        event_time=at,
        windows_event_id=eid,
        event_id=event_id or (str(eid) if eid is not None else None),
        user=user,
        target_user=target_user,
        host=host,
        src_ip=src_ip,
        dst_ip=dst_ip,
        logon_type=logon_type,
        auth_package=auth_package,
        message=message,
        category=category,
        title=message or (f"EventID {eid}" if eid else "event"),
        tags=tags or [],
        extracted_fields=extracted or {},
    )
    return ev.finalize(TENANT)


def _fin(events: List[CanonicalEvent]) -> List[CanonicalEvent]:
    return events


# --- one scenario per rule (name -> (events, expected_rule_codes)) ---

def scenarios() -> Dict[str, Dict]:
    D = "2026-07-21"
    s: Dict[str, Dict] = {}

    s["brute_force"] = {"expect": ["A1"], "events": [
        mk(f"{D}T22:10:{i:02d}Z", 4625, user="jsmith", host="WIN10-FIN-042", src_ip="203.0.113.44",
           logon_type="3", target_user="jsmith") for i in range(0, 60, 10)
    ]}

    s["recon_spray"] = {"expect": ["R1"], "events": [
        mk(f"{D}T21:{10+i}:00Z", 4625, user=f"user{i}", host="DC01", src_ip="198.51.100.7",
           target_user=f"user{i}") for i in range(0, 12)
    ]}

    s["off_hours_logon"] = {"expect": ["A2"], "events": [
        mk(f"{D}T02:15:00Z", 4624, user="afox", host="WIN10-HR-011", src_ip="10.0.0.20", logon_type="2"),
    ]}

    s["impossible_travel"] = {"expect": ["A3"], "events": [
        mk(f"{D}T14:00:00Z", 4624, user="mlee", host="WIN10-01", src_ip="10.0.0.5", logon_type="2"),
        mk(f"{D}T14:02:00Z", 4624, user="mlee", host="WIN10-02", src_ip="203.0.113.90", logon_type="2"),
    ]}

    s["pass_the_hash"] = {"expect": ["A4"], "events": [
        mk(f"{D}T14:05:00Z", 4624, user="svc_admin", host="SRV-DB-01", src_ip="10.0.0.44",
           logon_type="3", auth_package="NTLM"),
    ]}

    s["account_lockout"] = {"expect": ["A5"], "events": [
        mk(f"{D}T22:14:00Z", 4740, user="WIN10-FIN-042$", host="DC01", target_user="jsmith"),
    ]}

    s["privilege_escalation"] = {"expect": ["P1"], "events": [
        mk(f"{D}T14:10:00Z", 4624, user="ops", host="SRV-APP-01", src_ip="10.0.0.60", logon_type="2"),
        mk(f"{D}T14:10:20Z", 4672, user="ops", host="SRV-APP-01"),
    ]}

    s["new_admin_account"] = {"expect": ["P2"], "events": [
        mk(f"{D}T14:20:00Z", 4732, user="administrator", host="DC01", target_user="backdoor",
           extracted={"TargetGroupName": "Administrators"}),
    ]}

    s["account_created"] = {"expect": ["P3"], "events": [
        mk(f"{D}T14:21:00Z", 4720, user="administrator", host="DC01", target_user="temp_svc"),
    ]}

    s["password_reset"] = {"expect": ["P4"], "events": [
        mk(f"{D}T14:22:00Z", 4724, user="helpdesk", host="DC01", target_user="ceo"),
    ]}

    s["lateral_movement"] = {"expect": ["L1"], "events": [
        mk(f"{D}T15:0{i}:00Z", 4624, user="attacker", host=f"WKS-{i}", src_ip="10.0.0.99",
           logon_type="3") for i in range(1, 5)
    ]}

    s["smb_logon_spike"] = {"expect": ["L2"], "events": [
        mk(f"{D}T15:10:{i:02d}Z", 4624, user=f"u{i}", host="FILESRV-01", src_ip="10.0.0.150",
           logon_type="3") for i in range(0, 40, 10)
    ]}

    s["scheduled_task"] = {"expect": ["X1"], "events": [
        mk(f"{D}T16:00:00Z", 4698, user="attacker", host="SRV-APP-01",
           extracted={"TaskName": "\\Updater"}),
    ]}

    s["service_installed"] = {"expect": ["X2"], "events": [
        mk(f"{D}T16:01:00Z", 7045, user="SYSTEM", host="SRV-APP-01",
           extracted={"ServiceName": "EvilSvc"}),
    ]}

    s["audit_log_cleared"] = {"expect": ["X3"], "events": [
        mk(f"{D}T16:05:00Z", 1102, user="attacker", host="DC01"),
    ]}

    # Cross-source: SSH brute force from syslog (no Windows EventID).
    s["cross_source_brute_force"] = {"expect": ["A1"], "events": [
        mk(f"{D}T23:0{i}:00Z", source_type="syslog", src_ip="203.0.113.44",
           message="Failed password for invalid user root", category="Syslog",
           parser_confidence=1.0) for i in range(0, 6)
    ]}

    return s


def all_events() -> List[CanonicalEvent]:
    out: List[CanonicalEvent] = []
    for sc in scenarios().values():
        out.extend(sc["events"])
    return out
