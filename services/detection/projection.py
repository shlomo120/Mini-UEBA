"""Compact event projection shared by alert-detail and correlation outputs.

Matches the `eventSummary` shape in
contracts/schemas/correlation-response.schema.v1.json — only the fields a list
row renders; the full event is fetched by event_uid on expand.
"""
from __future__ import annotations

from typing import Dict

from .timeutil import event_dt, to_iso


def event_summary(ev) -> Dict:
    dt = event_dt(ev)
    return {
        "event_uid": getattr(ev, "event_uid", ""),
        "event_time": to_iso(dt) if dt else (getattr(ev, "event_time", "") or ""),
        "source_type": getattr(ev, "source_type", "") or "",
        "severity": getattr(ev, "severity", "info") or "info",
        "category": getattr(ev, "category", None),
        "title": getattr(ev, "title", None),
        "host": getattr(ev, "host", None),
        "user": getattr(ev, "user", None),
        "src_ip": getattr(ev, "src_ip", None),
        "dst_ip": getattr(ev, "dst_ip", None),
        "event_id": getattr(ev, "event_id", None),
        "windows_event_id": getattr(ev, "windows_event_id", None),
    }
