"""python-ingest FastAPI application.

Handlers are synchronous `def` (except where request-body streaming needs async),
so FastAPI runs blocking DB work in a threadpool — simple and robust for the MVP,
no async driver juggling. Startup runs idempotent migrations so the stack is
usable immediately after `docker compose up`.
"""
from __future__ import annotations

import logging
import os

from fastapi import FastAPI

from services.common.clients.clickhouse import close_client
from services.common.clients.postgres import close_pool

from . import migrations
from .routers import health, heartbeat, snmp, syslog, upload, webhook, wec

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
log = logging.getLogger("ingest")

app = FastAPI(title="Mini UEBA — python-ingest", version="2.0")

app.include_router(health.router)
app.include_router(heartbeat.router)
app.include_router(upload.router)
app.include_router(webhook.router)
app.include_router(syslog.router)
app.include_router(snmp.router)
app.include_router(wec.router)


@app.on_event("startup")
def _startup() -> None:
    if os.environ.get("INGEST_RUN_MIGRATIONS", "1") == "1":
        try:
            migrations.run_all()
        except Exception as exc:  # noqa: BLE001 — never crash-loop on migration hiccups
            log.warning("startup migrations incomplete: %s", exc)


@app.on_event("shutdown")
def _shutdown() -> None:
    close_client()
    close_pool()
