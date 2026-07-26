"""Liveness/readiness."""
from __future__ import annotations

from fastapi import APIRouter

from services.common.clients.clickhouse import get_client
from services.common.clients.postgres import cursor

router = APIRouter()


@router.get("/health")
def health() -> dict:
    return {"status": "ok"}


@router.get("/ready")
def ready() -> dict:
    checks = {"postgres": False, "clickhouse": False}
    try:
        with cursor() as cur:
            cur.execute("SELECT 1")
            cur.fetchone()
        checks["postgres"] = True
    except Exception:  # noqa: BLE001
        pass
    try:
        get_client().command("SELECT 1")
        checks["clickhouse"] = True
    except Exception:  # noqa: BLE001
        pass
    checks["status"] = "ok" if all(v for k, v in checks.items() if k != "status") else "degraded"
    return checks
