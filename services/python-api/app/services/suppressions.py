"""Soft-suppression of individual alerts/events (Phase 1 — delete & mute).

Two distinct, never-conflated semantics, stored per item in Postgres (so they
survive the detection worker re-deriving ClickHouse detections every cycle):

  deleted — soft delete. Hidden from ALL normal views and from active counts. The
            underlying evidence in ClickHouse is preserved (recoverable by restore).
            Destructive-intent → admin only, confirmed, audited.
  muted   — suppressed from DEFAULT views + active counts, but retrievable with
            include_muted and clearly marked. May be temporary (muted_until) or
            persistent (NULL). Non-destructive → analysts may mute. Audited.

Expired mutes (muted_until < now) are treated as not-muted (auto-unmute) and are
opportunistically cleaned up on load.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional, Set

from ..db import pg_exec, pg_query

log = logging.getLogger("api.suppressions")


def _audit(tenant_id, user_id, action: str, item_type: str, item_id: str, detail: Dict) -> None:
    try:
        pg_exec(
            "INSERT INTO audit_log (tenant_id, actor_user_id, action, target_type, target_id, detail) "
            "VALUES (%s, (SELECT id FROM users WHERE id = %s), %s, %s, %s, %s)",
            (tenant_id, user_id, action, item_type, item_id, json.dumps(detail)),
        )
    except Exception as exc:  # noqa: BLE001 — auditing never blocks the action
        log.warning("suppression audit write failed: %s", exc)


def load(tenant_id: str) -> Dict[str, Set[str]]:
    """Return active suppression id-sets for a tenant, auto-expiring stale mutes.
    Keys: deleted_alert, muted_alert, deleted_event, muted_event."""
    # opportunistic cleanup of expired mutes
    try:
        pg_exec("DELETE FROM item_suppressions WHERE action='muted' AND muted_until IS NOT NULL "
                "AND muted_until < now() AND tenant_id = %s", (tenant_id,))
    except Exception as exc:  # noqa: BLE001
        log.warning("expired-mute cleanup skipped: %s", exc)
    rows = pg_query(
        "SELECT item_type, item_id, action FROM item_suppressions WHERE tenant_id = %s",
        (tenant_id,))
    out: Dict[str, Set[str]] = {"deleted_alert": set(), "muted_alert": set(),
                                "deleted_event": set(), "muted_event": set()}
    for r in rows:
        key = f"{'deleted' if r['action'] == 'deleted' else 'muted'}_{r['item_type']}"
        if key in out:
            out[key].add(r["item_id"])
    return out


def exclusion_sql(column: str, ids: Set[str], param_name: str):
    """Build a ClickHouse ' AND <column> NOT IN {p:Array(String)}' fragment for a
    set of ids (empty set -> no fragment). Used to keep counts/lists free of
    suppressed items at the SQL level."""
    if not ids:
        return "", {}
    return f" AND {column} NOT IN {{{param_name}:Array(String)}}", {param_name: list(ids)}


def suppress(tenant_id: str, item_type: str, item_id: str, action: str,
             reason: Optional[str] = None, muted_minutes: Optional[int] = None,
             user_id: Optional[str] = None) -> Dict:
    """Upsert the suppression state for an item. action = 'deleted' | 'muted'."""
    if item_type not in ("alert", "event") or action not in ("deleted", "muted"):
        raise ValueError("invalid item_type/action")
    muted_until = None
    if action == "muted" and muted_minutes and muted_minutes > 0:
        muted_until = datetime.now(timezone.utc) + timedelta(minutes=int(muted_minutes))
    pg_exec(
        """
        INSERT INTO item_suppressions (tenant_id, item_type, item_id, action, reason, muted_until, created_by)
        VALUES (%s,%s,%s,%s,%s,%s,(SELECT id FROM users WHERE id = %s))
        ON CONFLICT (tenant_id, item_type, item_id) DO UPDATE
          SET action = EXCLUDED.action, reason = EXCLUDED.reason,
              muted_until = EXCLUDED.muted_until, created_by = EXCLUDED.created_by,
              created_at = now()
        """,
        (tenant_id, item_type, item_id, action, reason, muted_until, user_id),
    )
    _audit(tenant_id, user_id, f"{item_type}.{action}", item_type, item_id,
           {"reason": reason, "muted_until": muted_until.isoformat() if muted_until else None})
    return {"ok": True, "item_type": item_type, "item_id": item_id, "action": action,
            "muted_until": muted_until.isoformat() if muted_until else None}


def restore(tenant_id: str, item_type: str, item_id: str, user_id: Optional[str] = None) -> Dict:
    """Remove any suppression (un-delete / un-mute) for an item."""
    pg_exec("DELETE FROM item_suppressions WHERE tenant_id=%s AND item_type=%s AND item_id=%s",
            (tenant_id, item_type, item_id))
    _audit(tenant_id, user_id, f"{item_type}.restore", item_type, item_id, {})
    return {"ok": True, "item_type": item_type, "item_id": item_id, "action": "restored"}


def list_suppressions(tenant_id: str, item_type: Optional[str] = None) -> list:
    where = "tenant_id = %s"
    params = [tenant_id]
    if item_type in ("alert", "event"):
        where += " AND item_type = %s"
        params.append(item_type)
    return pg_query(
        f"SELECT item_type, item_id, action, reason, muted_until, created_at "
        f"FROM item_suppressions WHERE {where} ORDER BY created_at DESC LIMIT 500", tuple(params))
