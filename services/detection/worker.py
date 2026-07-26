"""Detection worker — the missing runtime piece.

Consumes stored normalized events and persists detections, evidence,
correlation edges, and entity rollups. Run as: `python -m services.detection.worker`.

POLL-BASED BY DESIGN (no queue/broker in the topology): python-ingest writes
normalized events straight to ClickHouse, and this worker POLLS — every
WORKER_INTERVAL_SECONDS it re-scans the last WORKER_LOOKBACK_HOURS of events per
tenant, runs the engine, and idempotently upserts results (detections is
ReplacingMergeTree by id; evidence/edges/rollups are ReplacingMergeTree too).
Re-processing the same window is therefore safe and converges — no duplicate
alerts, no lost recurrence. This is a deliberate architecture choice for the MVP,
not a stopgap; if a queue is ever justified, swapping the poll for a consumer
touches only this file.

Run once (no loop) with WORKER_ONCE=1 (used for validation / cron-style runs).
"""
from __future__ import annotations

import logging
import os
import time

from . import event_source, sink
from .engine import DetectionEngine

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"),
                    format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("detection.worker")

INTERVAL = int(os.environ.get("WORKER_INTERVAL_SECONDS", "30"))
LOOKBACK = int(os.environ.get("WORKER_LOOKBACK_HOURS", "24"))
RUN_ONCE = os.environ.get("WORKER_ONCE", "0") == "1"


def _load_configs(tenant_id: str):
    """Load per-tenant rule overrides (Phase 6) from Postgres and resolve them onto
    the defaults, so settings saved in the UI actually take effect. Falls back to
    defaults if the DB read fails."""
    from services.common.clients.postgres import cursor
    from .config import resolve
    overrides = {}
    try:
        with cursor() as cur:
            cur.execute(
                "SELECT rd.rule_code, rc.enabled, rc.threshold, rc.window_minutes, rc.severity_override, rc.params "
                "FROM rule_configurations rc JOIN rule_definitions rd ON rd.id = rc.rule_definition_id "
                "WHERE rc.tenant_id = %s", (tenant_id,))
            for code, enabled, threshold, window, sev, params in cur.fetchall():
                # Schema-driven extra params flow into RuleConfig.extra (Phase 3).
                extra = params if isinstance(params, dict) else {}
                overrides[code] = {"enabled": enabled, "threshold": threshold,
                                   "window_minutes": window, "severity_override": sev,
                                   "extra": extra}
    except Exception as exc:  # noqa: BLE001
        log.warning("could not load rule overrides for %s: %s", tenant_id, exc)
    return resolve(overrides)


def _heartbeat(totals: dict) -> None:
    """Write a real liveness heartbeat (Phase 7) so platform health reflects an
    actual signal from the worker, not an inference."""
    import json
    from services.common.clients.postgres import cursor
    try:
        with cursor() as cur:
            cur.execute(
                "INSERT INTO service_heartbeats (service, last_beat, detail) "
                "VALUES ('detection-worker', now(), %s) "
                "ON CONFLICT (service) DO UPDATE SET last_beat = now(), detail = EXCLUDED.detail",
                (json.dumps(totals),),
            )
    except Exception as exc:  # noqa: BLE001
        log.warning("heartbeat write failed: %s", exc)


def apply_min_confidence(alerts, configs):
    """Schema-driven `min_confidence` setting (Phase 3): drop detections whose
    confidence is below the rule's configured floor (0 = keep all). Reads the
    value from RuleConfig.extra, which is populated from rule_configurations.params.
    Pure/testable so the runtime consumption of the setting is verifiable."""
    def floor(a):
        cfg = configs.get(getattr(a, "rule_code", None))
        return float((cfg.extra or {}).get("min_confidence", 0) or 0) if cfg else 0.0
    return [a for a in alerts if float(getattr(a, "confidence", 1.0)) >= floor(a)]


def run_cycle() -> dict:
    totals = {"tenants": 0, "events": 0, "detections": 0, "evidence": 0, "edges": 0, "rollups": 0}
    for tenant_id in event_source.distinct_tenants(LOOKBACK):
        events = event_source.load_events(tenant_id, LOOKBACK)
        if not events:
            continue
        configs = _load_configs(tenant_id)  # per-tenant saved settings
        engine = DetectionEngine(configs=configs)
        alerts = engine.run(events, tenant_id)
        before = len(alerts)
        alerts = apply_min_confidence(alerts, configs)  # Phase 3 schema-driven setting
        if before != len(alerts):
            log.info("tenant=%s min_confidence dropped %d detection(s)", tenant_id, before - len(alerts))
        totals["tenants"] += 1
        totals["events"] += len(events)
        totals["detections"] += sink.write_detections(alerts)
        totals["evidence"] += sink.write_evidence(alerts)
        totals["edges"] += sink.write_correlation_edges(alerts)
        totals["rollups"] += sink.write_top_entities(tenant_id, events, alerts)
        log.info("tenant=%s events=%d detections=%d", tenant_id, len(events), len(alerts))
    return totals


def main() -> None:
    log.info("detection worker starting (interval=%ss lookback=%sh once=%s)", INTERVAL, LOOKBACK, RUN_ONCE)
    try:
        sink.migrate()
    except Exception as exc:  # noqa: BLE001
        log.warning("sink migrate incomplete: %s", exc)
    while True:
        try:
            totals = run_cycle()
            log.info("cycle done: %s", totals)
            _heartbeat(totals)
        except Exception as exc:  # noqa: BLE001 — never crash the loop
            log.exception("cycle failed: %s", exc)
        if RUN_ONCE:
            return
        time.sleep(INTERVAL)


if __name__ == "__main__":
    main()
