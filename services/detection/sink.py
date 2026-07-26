"""ClickHouse sink for detection-engine output.

Persists the engine's alerts into the designed tables:
  - detections           (ReplacingMergeTree by id -> idempotent upsert)
  - detection_evidence   (+ detection_evidence_by_event via MV)
  - correlation_edges    (chains behind each detection: anchor <-> supporting)
  - top_entities_rollups (per-entity/day counts backing Dashboard + Users)

migrate() extends the Phase-1 detections table with the alert v2 fields the UI
needs (primary_entity_*, summary, source_types, status, src_ip/dst_ip,
entity/correlation keys, timestamps), keeping the legacy affected_ip/event_count
columns populated for back-compat. Idempotent; safe to run every startup.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Dict, List

from services.common.clients.clickhouse import get_client

from .models import Alert
from .timeutil import parse_dt

_SEV_RANK = {"info": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}

_DETECTIONS_V2_COLUMNS = [
    "primary_entity_type LowCardinality(String) DEFAULT ''",
    "primary_entity_value String DEFAULT ''",
    "summary String DEFAULT ''",
    "src_ip String DEFAULT ''",
    "dst_ip String DEFAULT ''",
    "source_types Array(String) DEFAULT []",
    "status LowCardinality(String) DEFAULT 'active'",
    "entity_keys Array(String) DEFAULT []",
    "correlation_keys Array(String) DEFAULT []",
    "tags Array(String) DEFAULT []",
    "evidence_count UInt32 DEFAULT 0",
    "created_at DateTime64(3) DEFAULT now64(3)",
    "updated_at DateTime64(3) DEFAULT now64(3)",
]


def migrate() -> None:
    client = get_client()
    for coldef in _DETECTIONS_V2_COLUMNS:
        client.command(f"ALTER TABLE ueba.detections ADD COLUMN IF NOT EXISTS {coldef}")


def _dt(iso):
    if isinstance(iso, datetime):
        return iso
    dt = parse_dt(iso)
    return dt or datetime.now(timezone.utc)


def write_detections(alerts: List[Alert]) -> int:
    if not alerts:
        return 0
    cols = ["id", "tenant_id", "rule_code", "rule_name", "severity", "confidence",
            "first_seen", "last_seen", "affected_user", "affected_host", "affected_ip",
            "evidence_summary", "recommended_action", "matching_event_ids", "event_count",
            "primary_entity_type", "primary_entity_value", "summary", "src_ip", "dst_ip",
            "source_types", "status", "entity_keys", "correlation_keys", "tags",
            "evidence_count", "created_at", "updated_at"]
    now = datetime.now(timezone.utc)
    rows = []
    for a in alerts:
        rows.append([
            a.alert_id, a.tenant_id, a.rule_code, a.rule_name, a.severity, float(a.confidence),
            _dt(a.first_seen), _dt(a.last_seen), a.affected_user or "", a.affected_host or "",
            a.src_ip or "", a.evidence_summary, a.recommended_action, a.matching_event_ids,
            len(a.evidence),
            a.primary_entity_type, a.primary_entity_value, a.summary, a.src_ip or "", a.dst_ip or "",
            a.source_types, a.status, a.entity_keys, a.correlation_keys, a.tags,
            len(a.evidence), now, now,
        ])
    get_client().insert("ueba.detections", rows, column_names=cols)
    return len(rows)


def write_evidence(alerts: List[Alert]) -> int:
    rows = []
    for a in alerts:
        for ev in a.evidence:
            rows.append([a.tenant_id, a.alert_id, ev.event_uid, _dt(ev.event_time), ev.role])
    if not rows:
        return 0
    get_client().insert(
        "ueba.detection_evidence", rows,
        column_names=["tenant_id", "detection_id", "event_uid", "event_time", "role"],
    )
    return len(rows)


_REL_BY_ENTITY = {"user": "same_user", "ip": "same_ip", "host": "same_host"}


def write_correlation_edges(alerts: List[Alert]) -> int:
    """Materialize the chain behind each detection: anchor <-> each supporting
    event, tagged by the detection's primary pivot. Symmetric (both directions)
    so a lookup from either event finds the link."""
    now = datetime.now(timezone.utc)
    rows = []
    for a in alerts:
        anchor = next((e for e in a.evidence if e.role == "anchor"), None)
        if anchor is None or len(a.evidence) < 2:
            continue
        rel = _REL_BY_ENTITY.get(a.primary_entity_type, "rule_linked")
        window = int((_dt(a.last_seen) - _dt(a.first_seen)).total_seconds())
        for ev in a.evidence:
            if ev.event_uid == anchor.event_uid:
                continue
            for src, dst in ((anchor, ev), (ev, anchor)):
                eid = "edge_" + hashlib.sha1(
                    f"{a.alert_id}|{src.event_uid}|{dst.event_uid}|{rel}".encode()).hexdigest()[:16]
                rows.append([a.tenant_id, eid, src.event_uid, dst.event_uid, rel,
                             float(a.confidence), a.primary_entity_value, window,
                             _dt(src.event_time), now])
    if not rows:
        return 0
    get_client().insert(
        "ueba.correlation_edges", rows,
        column_names=["tenant_id", "edge_id", "src_event_uid", "dst_event_uid",
                      "relationship_type", "relationship_confidence", "pivot_value",
                      "window_seconds", "src_event_time", "created_at"],
    )
    return len(rows)


def write_top_entities(tenant_id: str, events, alerts: List[Alert]) -> int:
    """Recompute per-entity/day rollups from the window and upsert (ReplacingMergeTree
    idempotent). Backs the Dashboard 'top suspicious users/hosts' and Users view."""
    agg: Dict[tuple, dict] = {}

    def bucket(key_type, value, day, sev, last_seen):
        k = (key_type, value, day)
        cur = agg.setdefault(k, {"events": 0, "alerts": 0, "sev": "info", "last": last_seen})
        cur["events"] += 1
        if _SEV_RANK.get(sev, 0) > _SEV_RANK.get(cur["sev"], 0):
            cur["sev"] = sev
        if last_seen > cur["last"]:
            cur["last"] = last_seen

    for e in events:
        dt = parse_dt(getattr(e, "event_time", None))
        if dt is None:
            continue
        day = dt.date()
        sev = (getattr(e, "severity", "info") or "info").lower()
        for key in (getattr(e, "entity_keys", []) or []):
            if ":" in key:
                t, v = key.split(":", 1)
                if t in ("user", "host", "ip") and v:
                    bucket(t, v, day, sev, dt)

    for a in alerts:
        dt = _dt(a.last_seen)
        day = dt.date()
        for key in (a.entity_keys or []):
            if ":" in key:
                t, v = key.split(":", 1)
                k = (t, v, day)
                if k in agg:
                    agg[k]["alerts"] += 1

    if not agg:
        return 0
    rows = [[tenant_id, day, t, v, d["events"], d["alerts"], d["sev"], d["last"]]
            for (t, v, day), d in agg.items()]
    get_client().insert(
        "ueba.top_entities_rollups", rows,
        column_names=["tenant_id", "bucket_start", "entity_type", "entity_value",
                      "event_count", "alert_count", "max_severity", "last_seen"],
    )
    return len(rows)
