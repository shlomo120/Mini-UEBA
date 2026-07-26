"""Evidence bundle for the alert-detail (drill-down) view.

Given an alert and an optional lookup of the full events, produce the
alert → evidence list the UI shows on expand: the alert plus its supporting
events in time order, each tagged anchor/supporting with an offset from the
anchor. This is the "why did this fire / which events support it" view.
"""
from __future__ import annotations

from typing import Dict, List, Optional

from .models import Alert
from .projection import event_summary
from .timeutil import parse_dt


def build_alert_detail(alert: Alert, event_lookup: Optional[Dict] = None) -> Dict:
    event_lookup = event_lookup or {}
    ev_records = sorted(alert.evidence, key=lambda e: e.event_time or "")
    anchor = next((e for e in ev_records if e.role == "anchor"), ev_records[-1] if ev_records else None)
    anchor_dt = parse_dt(anchor.event_time) if anchor else None

    evidence: List[Dict] = []
    for e in ev_records:
        full = event_lookup.get(e.event_uid)
        row = event_summary(full) if full is not None else {
            "event_uid": e.event_uid, "event_time": e.event_time,
            "source_type": e.source_type, "event_id": e.event_id, "title": e.title,
        }
        dt = parse_dt(e.event_time)
        row["role"] = e.role
        row["time_offset_seconds"] = int((dt - anchor_dt).total_seconds()) if (dt and anchor_dt) else 0
        evidence.append(row)

    return {
        "alert": alert.to_dict(),
        "evidence": evidence,
        "evidence_count": len(evidence),
    }
