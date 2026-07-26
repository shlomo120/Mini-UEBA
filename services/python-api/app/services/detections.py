"""Alerts + correlation service.

SINGLE AUTHORITATIVE PATH: alerts are read from the detection worker's persisted
output — `ueba.detections` (FINAL for ReplacingMergeTree de-dup) and
`ueba.detection_evidence` — with disposition merged from Postgres. Reads are
scope-filtered (alert_filter) so a restricted user only ever sees in-scope alerts.

There is intentionally NO live-compute fallback (Phase 5). An earlier transitional
fallback recomputed alerts from raw events using the engine's *default* rule
configs when the detections table was empty — but that ignored per-tenant saved
settings (a rule a tenant disabled would still fire), so it could disagree with
the persisted path. Consistency and truthfulness win: if the worker hasn't
produced detections yet, the honest answer is an empty list (and platform health
shows the worker's real state). Empty scoped results therefore stay empty.

Correlation always queries live events (that is the design — a correlation is a
fresh windowed scan, not a cached artifact); linked_alerts are read from the
persisted detections.
"""
from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Dict, List, Optional

from services.detection.correlation import correlate

from ..db import ch_query, pg_exec, pg_query

_SEV_ORDER = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}

# Columns persisted on ueba.detections (Phase-1 base + worker v2 additions).
_DET_COLS = (
    "id, rule_code, rule_name, severity, confidence, first_seen, last_seen, "
    "created_at, updated_at, affected_user, affected_host, src_ip, dst_ip, "
    "evidence_summary, recommended_action, matching_event_ids, evidence_count, "
    "primary_entity_type, primary_entity_value, summary, source_types, status, "
    "entity_keys, correlation_keys, tags"
)

_EVENT_LOAD_COLS = (
    "event_uid, event_time, source_type, severity, category, title, host, user, "
    "target_user, src_ip, dst_ip, event_id, windows_event_id, logon_type, "
    "auth_package, message, parser_confidence, entity_keys, correlation_keys, normalized_json"
)


def _iso(v) -> str:
    return v.isoformat() if hasattr(v, "isoformat") else (str(v) if v else "")


# --------------------------------------------------------------------------- #
# persisted-detection reads
# --------------------------------------------------------------------------- #

def _row_to_alert(r: Dict, disposition: str = "open", assigned_to=None) -> Dict:
    return {
        "schema_version": "2.0",
        "alert_id": r["id"],
        "tenant_id": r.get("tenant_id", ""),
        "rule_id": None,
        "rule_code": r["rule_code"],
        "rule_name": r["rule_name"],
        "severity": r["severity"],
        "confidence": round(float(r.get("confidence") or 0), 2),
        "status": r.get("status") or "active",
        "first_seen": _iso(r.get("first_seen")),
        "last_seen": _iso(r.get("last_seen")),
        "created_at": _iso(r.get("created_at")),
        "updated_at": _iso(r.get("updated_at")),
        "source_types": list(r.get("source_types") or []),
        "source_count": len(set(r.get("source_types") or [])),
        "primary_entity_type": r.get("primary_entity_type") or "",
        "primary_entity_value": r.get("primary_entity_value") or "",
        "affected_user": r.get("affected_user") or None,
        "affected_host": r.get("affected_host") or None,
        "src_ip": r.get("src_ip") or None,
        "dst_ip": r.get("dst_ip") or None,
        "summary": r.get("summary") or "",
        "evidence_summary": r.get("evidence_summary") or "",
        "recommended_action": r.get("recommended_action") or "",
        "matching_event_ids": list(r.get("matching_event_ids") or []),
        "evidence_count": int(r.get("evidence_count") or 0),
        "entity_keys": list(r.get("entity_keys") or []),
        "correlation_keys": list(r.get("correlation_keys") or []),
        "tags": list(r.get("tags") or []),
        "disposition": disposition,
        "assigned_to": assigned_to,
        # deprecated aliases (legacy-parity-mapping §6)
        "id": r["id"],
        "affected_ip": r.get("src_ip") or None,
        "event_count": int(r.get("evidence_count") or 0),
    }


def _dispositions(tenant_id: str, alert_ids: List[str]) -> Dict[str, Dict]:
    if not alert_ids:
        return {}
    rows = pg_query(
        "SELECT detection_id, disposition, assigned_to FROM alert_dispositions "
        "WHERE tenant_id = %s AND detection_id = ANY(%s)",
        (tenant_id, alert_ids),
    )
    return {r["detection_id"]: r for r in rows}


def _persisted_alerts(tenant_id: str, severity: Optional[str], rule: Optional[str],
                      scope_sql: str = "", scope_params: Dict = None) -> List[Dict]:
    where = ["tenant_id = {t:String}"]
    params: Dict = {"t": tenant_id}
    if scope_params:
        params.update(scope_params)
    if severity:
        where.append("severity = {sev:String}"); params["sev"] = severity
    if rule:
        where.append("rule_code = {rule:String}"); params["rule"] = rule
    rows = ch_query(
        f"SELECT tenant_id, {_DET_COLS} FROM ueba.detections FINAL "
        f"WHERE {' AND '.join(where)}{scope_sql} ORDER BY last_seen DESC LIMIT 500",
        params,
    )
    disp = _dispositions(tenant_id, [r["id"] for r in rows])
    return [_row_to_alert(r, (disp.get(r["id"]) or {}).get("disposition", "open"),
                          (disp.get(r["id"]) or {}).get("assigned_to")) for r in rows]


def _sort_alerts(alerts: List[Dict]) -> List[Dict]:
    # severity band (Critical first), then last_seen descending
    alerts.sort(key=lambda x: x["last_seen"], reverse=True)
    alerts.sort(key=lambda x: _SEV_ORDER.get(x["severity"], 9))
    return alerts


def list_alerts(tenant_id: str, severity: Optional[str] = None, rule: Optional[str] = None,
                scopes: Optional[Dict] = None, include_muted: bool = False) -> List[Dict]:
    """Authoritative, scope-filtered alert list from persisted detections only.

    `scopes` is the effective-scopes dict (or None for admin/unrestricted). The
    detections columns are filtered via alert_filter, which fails closed for a
    restricted user whose scope can't be expressed on the detections table. An
    empty result is returned truthfully (no live-compute fallback).

    Soft-suppression (Phase 1): deleted alerts are always excluded; muted alerts
    are excluded unless include_muted, in which case they are returned marked with
    suppressed='muted'.
    """
    from .scoping import alert_filter
    from .suppressions import load as load_suppressions
    asql, aparams = alert_filter(scopes)
    alerts = _persisted_alerts(tenant_id, severity, rule, asql, aparams)
    sup = load_suppressions(tenant_id)
    deleted, muted = sup["deleted_alert"], sup["muted_alert"]
    out = []
    for a in alerts:
        aid = a.get("alert_id")
        if aid in deleted:
            continue
        if aid in muted:
            if not include_muted:
                continue
            a["suppressed"] = "muted"
        out.append(a)
    return _sort_alerts(out)


def alert_detail(tenant_id: str, alert_id: str) -> Optional[Dict]:
    rows = ch_query(
        f"SELECT tenant_id, {_DET_COLS} FROM ueba.detections FINAL "
        "WHERE tenant_id = {t:String} AND id = {id:String} LIMIT 1",
        {"t": tenant_id, "id": alert_id},
    )
    if not rows:
        return None  # not persisted → truthful 404 (no live-compute fallback, Phase 5)
    disp = _dispositions(tenant_id, [alert_id]).get(alert_id) or {}
    alert = _row_to_alert(rows[0], disp.get("disposition", "open"), disp.get("assigned_to"))

    ev_rows = ch_query(
        "SELECT event_uid, event_time, role FROM ueba.detection_evidence FINAL "
        "WHERE tenant_id = {t:String} AND detection_id = {id:String} ORDER BY event_time",
        {"t": tenant_id, "id": alert_id},
    )
    uids = [r["event_uid"] for r in ev_rows]
    enrich = {}
    if uids:
        for e in ch_query(
            "SELECT event_uid, event_time, source_type, severity, category, title, host, "
            "user, src_ip, dst_ip, event_id, windows_event_id FROM ueba.normalized_events "
            "WHERE tenant_id = {t:String} AND event_uid IN {uids:Array(String)}",
            {"t": tenant_id, "uids": uids},
        ):
            enrich[e["event_uid"]] = e

    anchor_time = None
    for r in ev_rows:
        if r["role"] == "anchor":
            anchor_time = r["event_time"]
    if anchor_time is None and ev_rows:
        anchor_time = ev_rows[-1]["event_time"]

    evidence = []
    for r in ev_rows:
        full = enrich.get(r["event_uid"], {})
        off = 0
        if anchor_time is not None and r["event_time"] is not None:
            off = int((r["event_time"] - anchor_time).total_seconds())
        evidence.append({
            "event_uid": r["event_uid"], "event_time": _iso(r["event_time"]),
            "role": r["role"], "time_offset_seconds": off,
            "title": full.get("title"), "event_id": full.get("event_id"),
            "windows_event_id": full.get("windows_event_id"),
            "host": full.get("host"), "user": full.get("user"),
            "src_ip": full.get("src_ip"), "source_type": full.get("source_type"),
            "severity": full.get("severity"),
        })
    return {"alert": alert, "evidence": evidence, "evidence_count": len(evidence)}


# --------------------------------------------------------------------------- #
# correlation (always live window scan; linked_alerts from persisted detections)
# --------------------------------------------------------------------------- #

def _to_event(row: Dict) -> SimpleNamespace:
    extracted = {}
    try:
        blob = json.loads(row.get("normalized_json") or "{}")
        extracted = blob.get("_extracted", blob) if isinstance(blob, dict) else {}
    except (ValueError, TypeError):
        pass
    return SimpleNamespace(
        event_uid=row["event_uid"], event_time=_iso(row.get("event_time")),
        source_type=row.get("source_type"), severity=row.get("severity"),
        category=row.get("category"), title=row.get("title"),
        host=row.get("host") or None, user=row.get("user") or None,
        target_user=row.get("target_user") or None,
        src_ip=row.get("src_ip") or None, dst_ip=row.get("dst_ip") or None,
        event_id=row.get("event_id") or None, windows_event_id=row.get("windows_event_id"),
        logon_type=row.get("logon_type") or None, auth_package=row.get("auth_package") or None,
        message=row.get("message"), parser_confidence=row.get("parser_confidence") or 1.0,
        entity_keys=list(row.get("entity_keys") or []),
        correlation_keys=list(row.get("correlation_keys") or []),
        extracted_fields=extracted, tags=[],
    )


def run_correlation(tenant_id: str, event_uid: str, pivots: List[str],
                    window_minutes: int, timeline_bucket_minutes: int = 0,
                    scope_sql: str = "", scope_params: Dict = None) -> Optional[Dict]:
    # Anchor + window are scope-filtered: a restricted user cannot correlate from
    # an event they can't see, nor pull in out-of-scope events.
    aparams = {"tenant": tenant_id, "uid": event_uid}
    if scope_params:
        aparams.update(scope_params)
    anchor_rows = ch_query(
        f"SELECT {_EVENT_LOAD_COLS} FROM ueba.normalized_events "
        "WHERE tenant_id = {tenant:String} AND event_uid = {uid:String}"
        f"{scope_sql} LIMIT 1",
        aparams,
    )
    if not anchor_rows:
        return None
    anchor = _to_event(anchor_rows[0])
    wparams = {"tenant": tenant_id, "a": anchor.event_time, "w": window_minutes}
    if scope_params:
        wparams.update(scope_params)
    win_rows = ch_query(
        f"SELECT {_EVENT_LOAD_COLS} FROM ueba.normalized_events "
        "WHERE tenant_id = {tenant:String} "
        "AND event_time BETWEEN parseDateTimeBestEffort({a:String}) - INTERVAL {w:UInt32} MINUTE "
        "AND parseDateTimeBestEffort({a:String}) + INTERVAL {w:UInt32} MINUTE "
        f"{scope_sql} ORDER BY event_time LIMIT 5000",
        wparams,
    )
    events = [_to_event(r) for r in win_rows]

    # linked_alerts from persisted detections (dicts; correlate() reads .get()).
    det = ch_query(
        "SELECT id AS alert_id, rule_code, rule_name, severity, matching_event_ids "
        "FROM ueba.detections FINAL WHERE tenant_id = {t:String} LIMIT 1000",
        {"t": tenant_id},
    )
    alerts = [{"alert_id": d["alert_id"], "rule_code": d["rule_code"],
               "rule_name": d["rule_name"], "severity": d["severity"],
               "matching_event_ids": list(d.get("matching_event_ids") or [])} for d in det]

    return correlate(anchor, events, pivots, window_minutes, alerts=alerts,
                     timeline_bucket_minutes=timeline_bucket_minutes)


def set_disposition(tenant_id: str, alert_id: str, disposition: str,
                    assigned_to: Optional[str] = None, user_id: Optional[str] = None) -> None:
    pg_exec(
        """
        INSERT INTO alert_dispositions (detection_id, tenant_id, disposition, assigned_to, updated_by)
        VALUES (%s,%s,%s,%s,%s)
        ON CONFLICT (detection_id) DO UPDATE
          SET disposition=EXCLUDED.disposition, assigned_to=EXCLUDED.assigned_to,
              updated_by=EXCLUDED.updated_by, updated_at=now()
        """,
        (alert_id, tenant_id, disposition, assigned_to, user_id),
    )
