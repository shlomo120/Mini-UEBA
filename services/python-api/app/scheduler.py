"""Lightweight internal scheduler (Phase 6) — retention on a timer.

Deliberately minimal: a single daemon thread inside python-api that calls the
retention run-and-record path on an interval. No external orchestrator. Overlap
is prevented by a Postgres advisory lock in retention.run_and_record (so even
multiple api replicas won't double-run), and every tick is recorded in
retention_runs, so outcomes and failures are visible in admin/health.

Config (env):
  RETENTION_SCHEDULE_ENABLED           "1" (default) to run, "0" to disable
  RETENTION_INTERVAL_HOURS             default 24
  RETENTION_SCHEDULE_INTERVAL_SECONDS  overrides the hours value (for testing)
  RETENTION_SCHEDULE_DRY_RUN           "1" to only count, "0" (default) to delete
"""
from __future__ import annotations

import logging
import os
import threading
import time

log = logging.getLogger("api.scheduler")


def _interval_seconds() -> float:
    override = os.environ.get("RETENTION_SCHEDULE_INTERVAL_SECONDS")
    if override:
        return float(override)
    return float(os.environ.get("RETENTION_INTERVAL_HOURS", "24")) * 3600.0


def _loop() -> None:
    interval = _interval_seconds()
    dry_run = os.environ.get("RETENTION_SCHEDULE_DRY_RUN", "0") == "1"
    tenant = os.environ.get("DEFAULT_TENANT_ID")
    log.info("retention scheduler started: every %.0fs, dry_run=%s", interval, dry_run)
    while True:
        time.sleep(interval)
        try:
            from .services.retention import run_and_record
            res = run_and_record(trigger="scheduled", dry_run=dry_run, tenant_id=tenant)
            log.info("scheduled retention: status=%s deleted=%s",
                     res.get("run_status"), res.get("total_deleted"))
        except Exception as exc:  # noqa: BLE001 — never let the scheduler thread die
            log.exception("scheduled retention tick errored: %s", exc)


def _delivery_loop() -> None:
    """Scheduled report delivery: drop alerts/events CSV to object storage on an
    interval. Disabled by default; requires a real archive backend."""
    interval = float(os.environ.get("REPORT_DELIVERY_INTERVAL_SECONDS")
                     or float(os.environ.get("REPORT_DELIVERY_INTERVAL_HOURS", "24")) * 3600.0)
    kinds = [k.strip() for k in os.environ.get("REPORT_DELIVERY_KINDS", "alerts,events").split(",") if k.strip()]
    tenant = os.environ.get("DEFAULT_TENANT_ID")
    log.info("report-delivery scheduler started: every %.0fs, kinds=%s", interval, kinds)
    while True:
        time.sleep(interval)
        for kind in kinds:
            try:
                from .services.delivery import deliver
                res = deliver(tenant, kind, trigger="scheduled")
                log.info("scheduled delivery %s: status=%s uri=%s", kind,
                         res.get("status"), res.get("object_uri"))
            except Exception as exc:  # noqa: BLE001
                log.exception("scheduled delivery %s errored: %s", kind, exc)


def start() -> None:
    if os.environ.get("RETENTION_SCHEDULE_ENABLED", "1") == "1":
        threading.Thread(target=_loop, daemon=True, name="retention-scheduler").start()
    else:
        log.info("retention scheduler disabled (RETENTION_SCHEDULE_ENABLED=0)")
    if os.environ.get("REPORT_DELIVERY_ENABLED", "0") == "1":
        threading.Thread(target=_delivery_loop, daemon=True, name="report-delivery-scheduler").start()
    else:
        log.info("report-delivery scheduler disabled (REPORT_DELIVERY_ENABLED=0)")
