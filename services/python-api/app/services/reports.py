"""Reporting / export (Phase 9).

Server-side CSV generation for alerts and events — authoritative and
scope-applied (unlike the interactive per-page client CSV export). Kept simple
and aligned to the product: two exports, no heavy reporting subsystem.
"""
from __future__ import annotations

import csv
import io
from typing import Dict, List

from . import detections, queries
from .scoping import event_filter, load_effective_scopes

_ALERT_COLS = ["alert_id", "rule_code", "rule_name", "severity", "confidence", "status",
               "first_seen", "last_seen", "primary_entity_type", "primary_entity_value",
               "src_ip", "evidence_count", "disposition", "evidence_summary"]
_EVENT_COLS = ["event_time", "severity", "category", "title", "host", "user",
               "src_ip", "dst_ip", "event_id", "windows_event_id", "source_type"]


def _csv(cols: List[str], rows: List[Dict]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow({c: r.get(c, "") for c in cols})
    return buf.getvalue()


def alerts_csv(tenant_id: str, user_id, role) -> str:
    scopes = load_effective_scopes(user_id, role)
    return _csv(_ALERT_COLS, detections.list_alerts(tenant_id, scopes=scopes))


def events_csv(tenant_id: str, user_id, role, limit: int = 10000) -> str:
    scopes = load_effective_scopes(user_id, role)
    esql, eparams = event_filter(scopes)
    rows = queries.list_events(tenant_id, {}, limit=limit, offset=0,
                               scope_sql=esql, scope_params=eparams)
    return _csv(_EVENT_COLS, rows)
