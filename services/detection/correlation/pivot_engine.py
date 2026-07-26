"""Correlation pivot engine — the server-side runCorrelation().

Given an anchor event, a corpus of events, the requested pivots, and a time
window, return everything related within the window, grouped and explained.
Output conforms to contracts/schemas/correlation-response.schema.v1.json.

Pivot vocabulary (Part D): user, ip (src_ip), host, eventid, dst_ip, source.
The first four are the current tool's exact vocabulary; dst_ip and source are the
deliberate, documented additions for this phase (see the schema's pivotKind enum
and docs/detection-correlation.md). Kept practical and fast: one linear pass over
the window, equality matches on the anchor's pivot values — no query language.
"""
from __future__ import annotations

from typing import Dict, List, Optional

from ..projection import event_summary
from ..timeutil import event_dt

PIVOTS = ("user", "ip", "host", "eventid", "dst_ip", "source")


def _pivot_value(ev, pivot: str) -> Optional[str]:
    if pivot == "user":
        return getattr(ev, "user", None)
    if pivot == "ip":
        return getattr(ev, "src_ip", None)
    if pivot == "host":
        return getattr(ev, "host", None)
    if pivot == "eventid":
        wid = getattr(ev, "windows_event_id", None)
        return str(wid) if wid is not None else (getattr(ev, "event_id", None) or None)
    if pivot == "dst_ip":
        return getattr(ev, "dst_ip", None)
    if pivot == "source":
        return getattr(ev, "source_type", None)
    return None


def _alerted_uids(alerts) -> set:
    uids = set()
    for a in alerts or []:
        ids = a.matching_event_ids if hasattr(a, "matching_event_ids") else a.get("matching_event_ids", [])
        uids.update(ids or [])
    return uids


def correlate(
    anchor,
    events: List,
    pivots: List[str],
    window_minutes: int,
    alerts: Optional[List] = None,
    timeline_bucket_minutes: int = 0,
) -> Dict:
    pivots = [p for p in pivots if p in PIVOTS] or ["user", "ip"]
    anchor_uid = getattr(anchor, "event_uid", None)
    anchor_dt = event_dt(anchor)
    wsec = window_minutes * 60
    anchor_vals = {p: _pivot_value(anchor, p) for p in pivots}
    alerted = _alerted_uids(alerts)

    matched: List[Dict] = []
    seen_anchor = False
    for ev in events:
        uid = getattr(ev, "event_uid", None)
        is_anchor = uid is not None and uid == anchor_uid
        dt = event_dt(ev)
        if is_anchor:
            seen_anchor = True
            mp: List[str] = []
        else:
            if dt is None or anchor_dt is None or abs((dt - anchor_dt).total_seconds()) > wsec:
                continue
            mp = [p for p in pivots if anchor_vals.get(p) and _pivot_value(ev, p) == anchor_vals[p]]
            if not mp:
                continue
        row = event_summary(ev)
        row["time_offset_seconds"] = int((dt - anchor_dt).total_seconds()) if (dt and anchor_dt) else 0
        row["matched_pivots"] = mp
        row["relationship_reason"] = "anchor" if is_anchor else \
            "; ".join(f"same {p}: {anchor_vals[p]}" for p in mp)
        row["relationship_strength"] = 1.0 if is_anchor else round(len(mp) / len(pivots), 2)
        row["has_alert"] = uid in alerted
        row["is_anchor"] = is_anchor
        matched.append(row)

    if not seen_anchor:  # ensure the anchor is always present at offset 0
        row = event_summary(anchor)
        row.update({"time_offset_seconds": 0, "matched_pivots": [], "relationship_reason": "anchor",
                    "relationship_strength": 1.0, "has_alert": anchor_uid in alerted, "is_anchor": True})
        matched.append(row)

    matched.sort(key=lambda m: (m["event_time"], not m["is_anchor"]))

    def _distinct(field):
        return sorted({m[field] for m in matched if m.get(field)})

    def _eventids():
        out = set()
        for m in matched:
            out.add(str(m["windows_event_id"]) if m.get("windows_event_id") is not None else (m.get("event_id") or ""))
        out.discard("")
        return sorted(out)

    grouped_stats = {
        "event_types": len(_eventids()),
        "hosts": len(_distinct("host")),
        "ips": len(_distinct("src_ip")),
        "users": len(_distinct("user")),
        "alerted_count": sum(1 for m in matched if m["has_alert"]),
        "source_types": len(_distinct("source_type")),
    }

    pivot_matches = []
    for p in pivots:
        val = anchor_vals.get(p)
        if not val:
            continue
        cnt = sum(1 for m in matched if not m["is_anchor"] and p in m["matched_pivots"])
        pivot_matches.append({"pivot": p, "value": str(val), "matched_count": cnt})

    matched_uids = {m["event_uid"] for m in matched}
    linked_alerts = []
    for a in alerts or []:
        aids = set(a.matching_event_ids if hasattr(a, "matching_event_ids") else a.get("matching_event_ids", []))
        inter = aids & matched_uids
        if inter:
            linked_alerts.append({
                "alert_id": a.alert_id if hasattr(a, "alert_id") else a.get("alert_id"),
                "rule_code": a.rule_code if hasattr(a, "rule_code") else a.get("rule_code"),
                "rule_name": a.rule_name if hasattr(a, "rule_name") else a.get("rule_name"),
                "severity": a.severity if hasattr(a, "severity") else a.get("severity"),
                "matched_event_uids": sorted(inter),
            })

    resp = {
        "schema_version": "1.0",
        "anchor_event": event_summary(anchor),
        "requested_pivots": pivots,
        "effective_window_minutes": window_minutes,
        "matched_events": matched,
        "matched_count": len(matched),
        "grouped_stats": grouped_stats,
        "pivot_matches": pivot_matches,
        "related_users": _distinct("user"),
        "related_hosts": _distinct("host"),
        "related_ips": _distinct("src_ip"),
        "related_event_ids": _eventids(),
        "linked_alerts": linked_alerts,
    }

    if timeline_bucket_minutes > 0 and anchor_dt is not None:
        buckets: Dict[str, int] = {}
        bsec = timeline_bucket_minutes * 60
        for m in matched:
            off = m["time_offset_seconds"]
            bucket_off = (off // bsec) * bsec
            key = bucket_off
            buckets[key] = buckets.get(key, 0) + 1
        from ..timeutil import to_iso
        from datetime import timedelta
        resp["timeline_buckets"] = [
            {"bucket_start": to_iso(anchor_dt + timedelta(seconds=k)), "count": v}
            for k, v in sorted(buckets.items())
        ]

    return resp
