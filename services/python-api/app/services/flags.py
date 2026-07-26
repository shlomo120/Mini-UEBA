"""Manual event promotion — "Incident" flags (Phase 3).

A reversible soft flag on an event marking it an incident / event of interest.
Product semantics (explicit): this is a STATUS on the event, not a new alert and
not a case record. It is stored in Postgres so it survives ClickHouse TTL/rederive,
shown as an INCIDENT badge in the event list and detail, is audited, and can be
unflagged. Kept intentionally minimal (no case-management subsystem).
"""
from __future__ import annotations

import json
import logging
from typing import Dict, Optional, Set

from ..db import pg_exec, pg_query

log = logging.getLogger("api.flags")
FLAG = "incident"


def _audit(tenant_id, user_id, action, event_uid, detail: Dict) -> None:
    try:
        pg_exec(
            "INSERT INTO audit_log (tenant_id, actor_user_id, action, target_type, target_id, detail) "
            "VALUES (%s, (SELECT id FROM users WHERE id = %s), %s, 'event', %s, %s)",
            (tenant_id, user_id, action, event_uid, json.dumps(detail)),
        )
    except Exception as exc:  # noqa: BLE001
        log.warning("flag audit write failed: %s", exc)


def load(tenant_id: str) -> Set[str]:
    """Set of event_uids currently flagged as incidents for a tenant."""
    rows = pg_query("SELECT event_uid FROM event_flags WHERE tenant_id = %s AND flag = %s",
                    (tenant_id, FLAG))
    return {r["event_uid"] for r in rows}


def flag(tenant_id: str, event_uid: str, note: Optional[str] = None,
         user_id: Optional[str] = None) -> Dict:
    pg_exec(
        "INSERT INTO event_flags (tenant_id, event_uid, flag, note, created_by) "
        "VALUES (%s,%s,%s,%s,(SELECT id FROM users WHERE id = %s)) "
        "ON CONFLICT (tenant_id, event_uid) DO UPDATE SET flag=EXCLUDED.flag, note=EXCLUDED.note, "
        "created_by=EXCLUDED.created_by, created_at=now()",
        (tenant_id, event_uid, FLAG, note, user_id),
    )
    _audit(tenant_id, user_id, "event.flag_incident", event_uid, {"note": note})
    return {"ok": True, "event_uid": event_uid, "flag": FLAG}


def unflag(tenant_id: str, event_uid: str, user_id: Optional[str] = None) -> Dict:
    pg_exec("DELETE FROM event_flags WHERE tenant_id=%s AND event_uid=%s", (tenant_id, event_uid))
    _audit(tenant_id, user_id, "event.unflag_incident", event_uid, {})
    return {"ok": True, "event_uid": event_uid, "flag": None}


def is_flagged(tenant_id: str, event_uid: str) -> bool:
    return bool(pg_query("SELECT 1 FROM event_flags WHERE tenant_id=%s AND event_uid=%s AND flag=%s",
                         (tenant_id, event_uid, FLAG)))


def list_incidents(tenant_id: str, limit: int = 500) -> list:
    return pg_query(
        "SELECT event_uid, note, created_at FROM event_flags WHERE tenant_id=%s AND flag=%s "
        "ORDER BY created_at DESC LIMIT %s", (tenant_id, FLAG, limit))
