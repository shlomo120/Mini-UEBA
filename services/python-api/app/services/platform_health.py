"""Internal platform health aggregation (Phase 4).

Probes the components python-api can actually reach and reports real status —
never a faked value. Components without a health endpoint or heartbeat (collectors,
and the worker before its first heartbeat) are *inferred* from recent activity in
ClickHouse and reported with status 'inferred' (NOT 'up') so the status word never
overstates what we actually confirmed; if there is no signal they are 'unknown'.
Only hard-confirmed liveness (a real probe or heartbeat) reports 'up'.
"""
from __future__ import annotations

import os
import urllib.request
from datetime import datetime, timezone
from typing import Dict, List

from ..db import ch_query, pg_query


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _c(name, status, detail="", last_activity=None, kind="service") -> Dict:
    return {"component": name, "kind": kind, "status": status, "detail": detail,
            "last_activity": last_activity, "checked_at": _now()}


def _http_ok(url: str, timeout=3.0) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:  # noqa: S310 (internal only)
            return 200 <= r.status < 300
    except Exception:  # noqa: BLE001
        return False


def _recent(iso, minutes: int) -> bool:
    if not iso:
        return False
    try:
        dt = iso if isinstance(iso, datetime) else datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - dt).total_seconds() < minutes * 60
    except (ValueError, TypeError):
        return False


def snapshot() -> List[Dict]:
    out: List[Dict] = []

    # --- PostgreSQL ---
    try:
        v = pg_query("SELECT version() AS v")
        out.append(_c("PostgreSQL", "up", (v[0]["v"][:40] if v else ""), kind="database"))
    except Exception as exc:  # noqa: BLE001
        out.append(_c("PostgreSQL", "down", str(exc)[:120], kind="database"))

    # --- ClickHouse (+ last ingest, event count) ---
    ch_last = None
    try:
        ver = ch_query("SELECT version() AS v")
        stats = ch_query("SELECT count() AS n, toString(max(ingest_time)) AS last FROM ueba.normalized_events")
        ch_last = stats[0]["last"] if stats else None
        detail = f"v{ver[0]['v']} · {stats[0]['n']} events" if ver and stats else ""
        out.append(_c("ClickHouse", "up", detail, last_activity=ch_last, kind="database"))
    except Exception as exc:  # noqa: BLE001
        out.append(_c("ClickHouse", "down", str(exc)[:120], kind="database"))

    # Redis was removed from the topology: detection is poll-based (no queue) and
    # dashboards read straight from ClickHouse, so there was no real broker/cache
    # role for it. It is intentionally absent from health rather than probed as
    # inert theater. See architecture.md.

    # --- python-api (self) ---
    out.append(_c("python-api", "up", "serving this request", kind="service"))

    # --- python-ingest (HTTP /health) ---
    ingest = os.environ.get("PYTHON_INGEST_URL", "http://python-ingest:8000")
    out.append(_c("python-ingest", "up" if _http_ok(ingest + "/health") else "down",
                  ingest, kind="service"))

    # --- detection-worker: REAL heartbeat (Phase 7), fall back to inference ---
    try:
        hb = pg_query("SELECT last_beat AS last FROM service_heartbeats "
                      "WHERE service = 'detection-worker'")  # Postgres datetime, not toString()
        if hb:
            last = hb[0]["last"]
            status = "up" if _recent(last, 5) else "down"
            out.append(_c("detection-worker", status, "heartbeat", last_activity=last, kind="worker"))
        else:
            d = ch_query("SELECT toString(max(updated_at)) AS last, count() AS n FROM ueba.detections")
            last = d[0]["last"] if d and d[0]["n"] else None
            # No heartbeat: we can only INFER liveness from detection writes. Never
            # report a hard-confirmed 'up' here — recent activity is 'inferred'.
            status = "unknown" if not last else ("inferred" if _recent(last, 60) else "degraded")
            out.append(_c("detection-worker", status,
                          "inferred from last detection write (no heartbeat yet)",
                          last_activity=last, kind="worker"))
    except Exception as exc:  # noqa: BLE001
        out.append(_c("detection-worker", "unknown", str(exc)[:120], kind="worker"))

    # --- retention scheduler (Phase 6): reflect the last recorded run ---
    try:
        from .retention import last_run
        lr = last_run()
        if not lr:
            out.append(_c("retention scheduler", "idle", "enabled; no runs recorded yet",
                          kind="job"))
        else:
            st = lr["status"]
            status = {"ok": "up", "failed": "down", "running": "up",
                      "skipped": "degraded"}.get(st, "unknown")
            detail = (f"last run {st}: deleted {lr['total_deleted']}"
                      + (f" — {lr['error']}" if lr.get("error") else ""))
            out.append(_c("retention scheduler", status, detail,
                          last_activity=lr.get("finished_at") or lr.get("started_at"), kind="job"))
    except Exception as exc:  # noqa: BLE001
        out.append(_c("retention scheduler", "unknown", str(exc)[:120], kind="job"))

    # --- collectors: REAL heartbeat first (Phase 3), inference only as labeled fallback ---
    for name, service, stype in (("syslog collector", "collector-syslog", "syslog"),
                                 ("snmp collector", "collector-snmp", "snmp"),
                                 ("windows-wec collector", "collector-windows-wec", "windows_wec")):
        try:
            out.append(_collector_health(name, service, stype))
        except Exception as exc:  # noqa: BLE001
            out.append(_c(name, "unknown", str(exc)[:120], kind="collector"))

    return out


def _collector_health(name: str, service: str, stype: str) -> Dict:
    """Heartbeat-backed collector status. States:
      up       — fresh heartbeat, active mode, events flowing
      idle     — fresh heartbeat but no recent events (or a scaffold collector)
      degraded — heartbeat reports forwarding failures
      down     — heartbeat exists but is stale (process likely dead)
      unknown  — never heartbeated → fall back to (labelled) event inference
    """
    import json
    hb = pg_query("SELECT last_beat AS last, detail FROM service_heartbeats WHERE service = %s",
                  (service,))
    if hb:
        last = hb[0]["last"]
        try:
            d = hb[0]["detail"] if isinstance(hb[0]["detail"], dict) else json.loads(hb[0]["detail"] or "{}")
        except (ValueError, TypeError):
            d = {}
        ver = d.get("version", "?")
        mode = d.get("mode", "active")
        self_status = d.get("status", "up")
        if not _recent(last, 2):  # heartbeat interval is 15s; 2 min = several missed beats
            return _c(name, "down", f"heartbeat stale — process likely down (v{ver})",
                      last_activity=last, kind="collector")
        if self_status == "degraded":
            return _c(name, "degraded", f"heartbeat reports forwarding failures (v{ver})",
                      last_activity=last, kind="collector")
        if mode == "scaffold" or self_status == "idle":
            note = " (scaffold — live collection not implemented)" if mode == "scaffold" else ""
            return _c(name, "idle", f"heartbeat: alive, not collecting{note} (v{ver})",
                      last_activity=last, kind="collector")
        # active + healthy beat: up if events are actually flowing, else idle
        le = d.get("last_event_epoch")
        flowing = bool(le) and (datetime.now(timezone.utc).timestamp() - float(le)) < 900
        if flowing:
            return _c(name, "up", f"heartbeat: forwarding events (v{ver})",
                      last_activity=last, kind="collector")
        return _c(name, "idle", f"heartbeat: alive, no events in last 15m (v{ver})",
                  last_activity=last, kind="collector")

    # No heartbeat row → fall back to event inference, clearly labelled.
    rows = ch_query(
        "SELECT toString(max(event_time)) AS last, count() AS n FROM ueba.normalized_events "
        "WHERE source_type = {s:String}", {"s": stype})
    last = rows[0]["last"] if rows and rows[0]["n"] else None
    status = "inferred" if _recent(last, 60) else "unknown"
    detail = ("inferred from last event (no collector heartbeat)" if last
              else "no heartbeat and no events (may be idle/not configured)")
    return _c(name, status, detail, last_activity=last, kind="collector")
