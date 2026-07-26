"""ClickHouse event source for the detection worker.

Loads stored normalized events back into lightweight objects the engine can
consume (same attribute surface the engine expects). Kept here (not imported
from python-api) so the detection service stays self-contained in its own image.
"""
from __future__ import annotations

import json
from types import SimpleNamespace
from typing import List

from services.common.clients.clickhouse import get_client

# NB: do NOT alias `toString(event_time) AS event_time` — the alias shadows the
# real column in WHERE/ORDER BY and yields a String-vs-DateTime type error.
# clickhouse-connect returns a native datetime; we ISO-format it in Python.
_COLS = (
    "event_uid, event_time, source_type, severity, category, "
    "title, host, user, target_user, src_ip, dst_ip, event_id, windows_event_id, "
    "logon_type, auth_package, message, parser_confidence, entity_keys, correlation_keys, "
    "normalized_json"
)


def _iso(v) -> str:
    return v.isoformat() if hasattr(v, "isoformat") else (str(v) if v else "")


def _to_event(row: dict) -> SimpleNamespace:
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


def _rows(sql: str, params: dict) -> List[dict]:
    res = get_client().query(sql, parameters=params)
    cols = res.column_names
    return [dict(zip(cols, r)) for r in res.result_rows]


def distinct_tenants(hours: int) -> List[str]:
    rows = _rows(
        "SELECT DISTINCT tenant_id FROM ueba.normalized_events "
        "WHERE event_time >= now() - INTERVAL {h:UInt32} HOUR",
        {"h": hours},
    )
    return [r["tenant_id"] for r in rows]


def load_events(tenant_id: str, hours: int, limit: int = 50000) -> List[SimpleNamespace]:
    rows = _rows(
        f"SELECT {_COLS} FROM ueba.normalized_events "
        "WHERE tenant_id = {t:String} AND event_time >= now() - INTERVAL {h:UInt32} HOUR "
        "ORDER BY event_time LIMIT {lim:UInt32}",
        {"t": tenant_id, "h": hours, "lim": limit},
    )
    return [_to_event(r) for r in rows]
