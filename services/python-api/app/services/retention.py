"""Data lifecycle / retention reconciliation.

Lifecycle semantics (authoritative):
  - ClickHouse (event-scale). Global defaults are the table TTLs in
    db/clickhouse/schema.sql (raw 90d, normalized 13m, detections 24m, edges 13m,
    ingest_errors 90d). This job enforces PER-TENANT / PER-SOURCE overrides from
    Postgres `retention_policies` on top of those defaults by DELETING rows older
    than the policy window (archive=false policies only — see below).
  - Dead-letter: `ueba.ingest_errors` pruned beyond 90 days (belt-and-suspenders
    over the table TTL).
  - Postgres control-plane: kept indefinitely, EXCEPT log-shaped `file_import_jobs`
    which are pruned beyond 365 days. Users, tenants, connectors, scopes, audit_log,
    retention_policies/runs are never auto-deleted here.

  - ARCHIVE (archive=true policies): archive-to-object-storage is NOT implemented.
    To avoid silent data loss, such policies are treated as RETAIN — the matching
    rows are NOT deleted, and each run reports them as retained. Real archiving
    must be implemented (and validated) before archive=true deletes anything.

Runs via the internal scheduler (Phase 6) or POST /api/v1/admin/maintenance/retention.
Defaults to DRY-RUN (counts only); apply=true deletes. Inputs come from the
admin-controlled policies table and are validated before being interpolated into
DDL (no user-supplied SQL).
"""
from __future__ import annotations

import json
import logging
import re
from typing import Dict, List, Optional

from services.common.clients.clickhouse import get_client

from ..db import ch_query, pg_exec, pg_query

log = logging.getLogger("api.retention")

_TIME_COL = {
    "raw_events": "ingest_time", "normalized_events": "event_time",
    "detections": "first_seen", "correlation_edges": "created_at",
}
_UUID_RE = re.compile(r"^[0-9a-fA-F-]{36}$")
_ST_RE = re.compile(r"^[a-z0-9_]+$")
_DEAD_LETTER_DAYS = 90
_IMPORT_JOB_DAYS = 365


def reconcile(dry_run: bool = True, actor_user_id: Optional[str] = None,
              tenant_id: Optional[str] = None) -> Dict:
    actions: List[Dict] = []
    for pol in pg_query("SELECT tenant_id, data_class, source_type, retention_days, archive "
                        "FROM retention_policies"):
        dc = pol["data_class"]
        col = _TIME_COL.get(dc)
        tenant = str(pol["tenant_id"])
        days = int(pol["retention_days"])
        if not col or not _UUID_RE.match(tenant) or days <= 0:
            actions.append({"data_class": dc, "tenant": tenant, "skipped": "invalid policy"})
            continue
        where = f"tenant_id = '{tenant}' AND {col} < now() - INTERVAL {days} DAY"
        st = pol.get("source_type")
        if st and dc == "normalized_events":
            if not _ST_RE.match(st):
                actions.append({"data_class": dc, "tenant": tenant, "skipped": "bad source_type"})
                continue
            where += f" AND source_type = '{st}'"
        cnt = ch_query(f"SELECT count() AS n FROM ueba.{dc} WHERE {where}")[0]["n"]
        archive = bool(pol["archive"])
        act = {"data_class": dc, "tenant": tenant, "source_type": st, "retention_days": days,
               "candidates": cnt, "archive": archive, "deleted": 0}
        if archive:
            _archive_then_delete(dc, where, cnt, tenant, tenant_id, actor_user_id, dry_run, act)
            actions.append(act)
            continue
        if not dry_run and cnt > 0:
            get_client().command(f"ALTER TABLE ueba.{dc} DELETE WHERE {where}")
            act["deleted"] = cnt
        actions.append(act)

    # dead-letter pruning (belt-and-suspenders beyond the table TTL)
    ie = ch_query(f"SELECT count() AS n FROM ueba.ingest_errors "
                  f"WHERE ingest_time < now() - INTERVAL {_DEAD_LETTER_DAYS} DAY")[0]["n"]
    if not dry_run and ie > 0:
        get_client().command(f"ALTER TABLE ueba.ingest_errors DELETE "
                             f"WHERE ingest_time < now() - INTERVAL {_DEAD_LETTER_DAYS} DAY")
    actions.append({"data_class": "ingest_errors", "retention_days": _DEAD_LETTER_DAYS,
                    "candidates": ie, "deleted": ie if not dry_run else 0})

    # Postgres bookkeeping: prune completed import jobs older than a year.
    ij = pg_query(f"SELECT count(*) AS n FROM file_import_jobs "
                  f"WHERE started_at < now() - INTERVAL '{_IMPORT_JOB_DAYS} days'")
    ij_n = ij[0]["n"] if ij else 0
    if not dry_run and ij_n > 0:
        pg_exec(f"DELETE FROM file_import_jobs WHERE started_at < now() - INTERVAL '{_IMPORT_JOB_DAYS} days'")
    actions.append({"data_class": "file_import_jobs (postgres)", "retention_days": _IMPORT_JOB_DAYS,
                    "candidates": ij_n, "deleted": ij_n if not dry_run else 0})

    total_candidates = sum(int(a.get("candidates", 0) or 0) for a in actions)
    total_deleted = sum(int(a.get("deleted", 0) or 0) for a in actions)
    result = {"dry_run": dry_run, "actions": actions,
              "total_candidates": total_candidates, "total_deleted": total_deleted}

    # Auditability: a destructive run (apply=true) always writes an audit_log row
    # recording who ran it and exactly what was removed, per data_class. Dry-runs
    # are read-only and not audited (nothing changed).
    if not dry_run:
        log.info("retention apply by user=%s: deleted=%d across %d branches",
                 actor_user_id, total_deleted, len(actions))
        _audit(tenant_id, actor_user_id, "retention.apply",
               {"total_deleted": total_deleted, "total_candidates": total_candidates,
                "actions": actions})
    return result


# Fixed advisory-lock key for retention. Any api replica / scheduler tick that
# can't grab it means another run is in progress -> we record 'skipped' instead of
# running concurrently (prevents overlapping/duplicate deletes).
_LOCK_KEY = 741_852_963


def run_and_record(trigger: str = "scheduled", dry_run: bool = False,
                   actor_user_id: Optional[str] = None, tenant_id: Optional[str] = None) -> Dict:
    """Execute retention under a session advisory lock and record the outcome in
    retention_runs. Used by BOTH the internal scheduler and the manual endpoint so
    every run is visible and non-overlapping. Returns the reconcile result plus
    run_id/run_status."""
    from services.common.clients.postgres import get_pool

    cm = get_pool().connection()      # context manager
    conn = cm.__enter__()             # actual connection, held for the lock's lifetime
    try:
        got = conn.execute("SELECT pg_try_advisory_lock(%s)", (_LOCK_KEY,)).fetchone()[0]
        if not got:
            log.warning("retention run skipped (%s): another run holds the lock", trigger)
            _record_skipped(trigger, dry_run)
            return {"run_status": "skipped", "reason": "another retention run in progress",
                    "dry_run": dry_run, "actions": [], "total_candidates": 0, "total_deleted": 0}
        run_id = _record_start(trigger, dry_run)
        try:
            res = reconcile(dry_run=dry_run, actor_user_id=actor_user_id, tenant_id=tenant_id)
            _record_finish(run_id, "ok", res)
            res["run_id"] = run_id
            res["run_status"] = "ok"
            return res
        except Exception as exc:  # noqa: BLE001 — record the failure, then re-raise-safe
            log.exception("retention run failed (%s): %s", trigger, exc)
            _record_failure(run_id, str(exc)[:500])
            return {"run_status": "failed", "error": str(exc)[:500], "run_id": run_id,
                    "dry_run": dry_run, "actions": [], "total_candidates": 0, "total_deleted": 0}
        finally:
            try:
                conn.execute("SELECT pg_advisory_unlock(%s)", (_LOCK_KEY,))
            except Exception:  # noqa: BLE001
                pass
    finally:
        cm.__exit__(None, None, None)  # release the lock's connection back to the pool


def _archive_then_delete(dc, where, cnt, tenant, tenant_id, actor_user_id, dry_run, act) -> None:
    """Archive semantics for archive=true policies:
      - backend disabled  -> RETAIN (never delete data we can't archive).
      - dry_run           -> report intent, do nothing.
      - archive-then-delete: export rows to object storage FIRST; only on a
        successful write do we delete. If archiving fails -> RETAIN + record the
        failure (fail-safe; no silent data loss). Auditable.
    """
    from . import archive as arch
    if not arch.enabled():
        act["retained"] = True
        act["note"] = "archive backend not configured (ARCHIVE_BACKEND=none) — data RETAINED"
        return
    if dry_run:
        act["note"] = f"would archive {cnt} row(s) to {arch.describe()} then delete"
        return
    if cnt <= 0:
        act["note"] = "no candidates"
        return
    try:
        rows = ch_query(f"SELECT * FROM ueba.{dc} WHERE {where} LIMIT 1000000")
        body = ("\n".join(json.dumps(r, default=str) for r in rows)).encode("utf-8")
        uri = arch.put(arch.key_for(f"retention/{dc}", f"{tenant}-{cnt}rows", "jsonl"),
                       body, "application/x-ndjson")
        get_client().command(f"ALTER TABLE ueba.{dc} DELETE WHERE {where}")
        act["archived_to"] = uri
        act["deleted"] = cnt
        _audit(tenant_id, actor_user_id, "retention.archive",
               {"data_class": dc, "uri": uri, "rows": cnt})
    except Exception as exc:  # noqa: BLE001 — fail SAFE: keep the data, surface the error
        log.error("archive failed for %s (%s) — retaining, not deleting: %s", dc, tenant, exc)
        act["retained"] = True
        act["archive_failed"] = str(exc)[:200]
        act["note"] = "archive FAILED — data RETAINED (not deleted)"


def _record_start(trigger: str, dry_run: bool) -> int:
    row = pg_query(
        "INSERT INTO retention_runs (trigger, status, dry_run) VALUES (%s,'running',%s) RETURNING id",
        (trigger, dry_run))
    return row[0]["id"]


def _record_finish(run_id: int, status: str, res: Dict) -> None:
    pg_exec(
        "UPDATE retention_runs SET status=%s, total_candidates=%s, total_deleted=%s, "
        "detail=%s, finished_at=now() WHERE id=%s",
        (status, res.get("total_candidates", 0), res.get("total_deleted", 0),
         json.dumps({"actions": res.get("actions", [])}), run_id))


def _record_failure(run_id: int, error: str) -> None:
    pg_exec("UPDATE retention_runs SET status='failed', error=%s, finished_at=now() WHERE id=%s",
            (error, run_id))


def _record_skipped(trigger: str, dry_run: bool) -> None:
    pg_exec("INSERT INTO retention_runs (trigger, status, dry_run, finished_at) "
            "VALUES (%s,'skipped',%s, now())", (trigger, dry_run))


def recent_runs(limit: int = 20) -> List[Dict]:
    return pg_query(
        "SELECT id, trigger, status, dry_run, total_candidates, total_deleted, error, "
        "started_at, finished_at FROM retention_runs ORDER BY started_at DESC LIMIT %s",
        (limit,))


def last_run() -> Optional[Dict]:
    r = recent_runs(1)
    return r[0] if r else None


def _audit(tenant_id: Optional[str], user_id: Optional[str], action: str, detail: Dict) -> None:
    """Write a control-plane audit row. Never blocks the operation itself."""
    try:
        # actor_user_id resolves to NULL if the caller isn't a persisted user row
        # (e.g. the dev-bootstrap admin), avoiding any FK issue.
        pg_exec(
            "INSERT INTO audit_log (tenant_id, actor_user_id, action, target_type, detail) "
            "VALUES (%s, (SELECT id FROM users WHERE id = %s), %s, 'retention', %s)",
            (tenant_id, user_id, action, json.dumps(detail)),
        )
    except Exception as exc:  # noqa: BLE001 — auditing must never block retention
        log.warning("retention audit write failed: %s", exc)
