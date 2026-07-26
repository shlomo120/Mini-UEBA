"""Report delivery to object storage (Phase 2).

Generates the alerts/events CSV (the same authoritative export used by the
download endpoint) and drops it into the archive backend, recording every attempt
in report_deliveries and audit_log. Used by the on-demand admin endpoint and the
scheduled delivery loop. Fails honestly: a failed put records status='failed' with
the error and writes nothing partial.
"""
from __future__ import annotations

import json
import logging
from typing import Dict, Optional

from ..db import pg_exec, pg_query
from . import archive, reports

log = logging.getLogger("api.delivery")


def _audit(tenant_id, user_id, action, detail: Dict) -> None:
    try:
        pg_exec(
            "INSERT INTO audit_log (tenant_id, actor_user_id, action, target_type, detail) "
            "VALUES (%s, (SELECT id FROM users WHERE id = %s), %s, 'report', %s)",
            (tenant_id, user_id, action, json.dumps(detail)),
        )
    except Exception as exc:  # noqa: BLE001
        log.warning("delivery audit write failed: %s", exc)


def deliver(tenant_id: str, kind: str, trigger: str = "manual",
            user_id: Optional[str] = None) -> Dict:
    """Generate <kind>.csv and drop it to object storage. kind = alerts | events.
    Delivery uses admin visibility (full tenant export)."""
    if kind not in ("alerts", "events"):
        raise ValueError("kind must be 'alerts' or 'events'")
    if not archive.enabled():
        rec = _record(tenant_id, kind, trigger, "failed", None, 0,
                      "archive backend disabled (ARCHIVE_BACKEND=none)", user_id)
        return {"ok": False, "error": "archive backend disabled", **rec}
    try:
        body = (reports.alerts_csv(tenant_id, None, "admin") if kind == "alerts"
                else reports.events_csv(tenant_id, None, "admin")).encode("utf-8")
        rows = max(0, body.count(b"\n") - 1)  # minus header
        uri = archive.put(archive.key_for(f"reports/{kind}", kind, "csv"), body, "text/csv")
        rec = _record(tenant_id, kind, trigger, "ok", uri, rows, None, user_id)
        _audit(tenant_id, user_id, "report.deliver", {"kind": kind, "uri": uri, "rows": rows,
                                                       "trigger": trigger})
        return {"ok": True, "object_uri": uri, "row_count": rows, **rec}
    except Exception as exc:  # noqa: BLE001 — record the failure, never partial
        log.error("report delivery failed (%s/%s): %s", kind, trigger, exc)
        rec = _record(tenant_id, kind, trigger, "failed", None, 0, str(exc)[:300], user_id)
        return {"ok": False, "error": str(exc)[:300], **rec}


def _record(tenant_id, kind, trigger, status, uri, rows, error, user_id) -> Dict:
    row = pg_query(
        "INSERT INTO report_deliveries (tenant_id, kind, trigger, status, object_uri, row_count, "
        "error, created_by) VALUES (%s,%s,%s,%s,%s,%s,%s,(SELECT id FROM users WHERE id=%s)) "
        "RETURNING id, created_at",
        (tenant_id, kind, trigger, status, uri, rows, error, user_id))
    return {"delivery_id": row[0]["id"], "status": status}


def recent(tenant_id: str, limit: int = 20) -> list:
    return pg_query(
        "SELECT id, kind, trigger, status, object_uri, row_count, error, created_at "
        "FROM report_deliveries WHERE tenant_id = %s ORDER BY created_at DESC LIMIT %s",
        (tenant_id, limit))
