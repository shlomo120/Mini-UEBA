"""Alert grouping — merge multiple firings of the same rule for the same primary
entity (same alert_id) into one alert that spans first_seen..last_seen and unions
their evidence. This is the current tool's per-key dedup, made explicit.

first_seen/last_seen are UTC ISO strings with identical offset, so lexicographic
min/max equals chronological min/max.
"""
from __future__ import annotations

from typing import Dict, List

from .models import Alert


def _refresh_roles(alert: Alert) -> None:
    if not alert.evidence:
        return
    latest = max(alert.evidence, key=lambda e: e.event_time or "")
    for e in alert.evidence:
        e.role = "anchor" if e is latest else "supporting"


def _merge(base: Alert, other: Alert) -> None:
    seen = {e.event_uid for e in base.evidence}
    for e in other.evidence:
        if e.event_uid and e.event_uid not in seen:
            base.evidence.append(e)
            seen.add(e.event_uid)
    if other.first_seen and (not base.first_seen or other.first_seen < base.first_seen):
        base.first_seen = other.first_seen
    if other.last_seen and other.last_seen > base.last_seen:
        base.last_seen = other.last_seen
    base.source_types = sorted(set(base.source_types) | set(other.source_types))
    base.entity_keys = sorted(set(base.entity_keys) | set(other.entity_keys))
    base.correlation_keys = sorted(set(base.correlation_keys) | set(other.correlation_keys))
    base.confidence = max(base.confidence, other.confidence)


def group_alerts(alerts: List[Alert]) -> List[Alert]:
    by_id: Dict[str, Alert] = {}
    for a in alerts:
        if a.alert_id in by_id:
            _merge(by_id[a.alert_id], a)
        else:
            by_id[a.alert_id] = a
    grouped = list(by_id.values())
    for a in grouped:
        _refresh_roles(a)
        # For multi-event rules, reflect the merged count in the evidence summary.
        if len(a.evidence) > 1 and a.rule_code in ("A2",):
            a.evidence_summary = f"{len(a.evidence)}x off-hours logon by {a.primary_entity_value}"
    return grouped
