"""Factory reset — wipe all event & alert data for a tenant (admin, destructive).

Deletes ingested + derived event/alert data (ClickHouse event/detection tables +
the related Postgres per-item state), scoped to the caller's tenant. PRESERVES
control-plane config: users/roles/scopes, connectors/source_systems, rule
definitions/configurations, retention policies, and the audit_log (the reset is
itself audited). Guarded: admin-only + an explicit confirm token at the endpoint.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Dict

from services.common.clients.clickhouse import get_client

from ..db import ch_query, pg_exec, pg_query

log = logging.getLogger("api.reset")
_UUID_RE = re.compile(r"^[0-9a-fA-F-]{36}$")

# ClickHouse event/detection tables (all carry tenant_id).
_CH_TABLES = [
    "raw_events", "normalized_events", "detections", "detection_evidence",
    "detection_evidence_by_event", "correlation_edges", "top_entities_rollups",
    "event_rollups_hourly", "event_rollups_daily", "source_ingest_metrics", "ingest_errors",
]
# Postgres per-item state tied to events/alerts (NOT config).
_PG_TABLES = ["item_suppressions", "event_flags", "alert_dispositions", "file_import_jobs"]


def data_counts(tenant_id: str) -> Dict:
    """Cheap current counts for the confirmation screen."""
    def ch_count(t):
        try:
            return int(ch_query(f"SELECT count() AS n FROM ueba.{t} WHERE tenant_id = {{t:String}}",
                                {"t": tenant_id})[0]["n"])
        except Exception:  # noqa: BLE001
            return 0
    return {"events": ch_count("normalized_events"), "detections": ch_count("detections"),
            "raw": ch_count("raw_events")}


def factory_reset(tenant_id: str, actor_user_id=None, actor_email=None) -> Dict:
    if not _UUID_RE.match(str(tenant_id)):
        raise ValueError("invalid tenant")
    before = data_counts(tenant_id)
    ch_wiped, pg_wiped = [], []
    for t in _CH_TABLES:
        try:
            get_client().command(f"ALTER TABLE ueba.{t} DELETE WHERE tenant_id = '{tenant_id}'")
            ch_wiped.append(t)
        except Exception as exc:  # noqa: BLE001 — skip a missing table, keep going
            log.warning("reset: CH delete %s skipped: %s", t, exc)
    for t in _PG_TABLES:
        try:
            pg_exec(f"DELETE FROM {t} WHERE tenant_id = %s", (tenant_id,))
            pg_wiped.append(t)
        except Exception as exc:  # noqa: BLE001
            log.warning("reset: PG delete %s skipped: %s", t, exc)
    _audit(tenant_id, actor_user_id, actor_email, before, ch_wiped, pg_wiped)
    log.warning("FACTORY RESET tenant=%s by=%s wiped events=%d detections=%d",
                tenant_id, actor_email or actor_user_id, before["events"], before["detections"])
    return {"ok": True, "wiped": before, "clickhouse_tables": ch_wiped, "postgres_tables": pg_wiped}


def _audit(tenant_id, user_id, email, before, ch_wiped, pg_wiped) -> None:
    try:
        pg_exec(
            "INSERT INTO audit_log (tenant_id, actor_user_id, actor_email, action, target_type, detail) "
            "VALUES (%s, (SELECT id FROM users WHERE id = %s), %s, 'system.factory_reset', 'system', %s)",
            (tenant_id, user_id, email,
             json.dumps({"wiped": before, "clickhouse": ch_wiped, "postgres": pg_wiped})),
        )
    except Exception as exc:  # noqa: BLE001 — auditing must never block the reset
        log.warning("reset audit write failed: %s", exc)
