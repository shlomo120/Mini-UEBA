"""python-api FastAPI application. Sync handlers -> threadpool (blocking DB), like
python-ingest. Serves php-web over the internal network only.
"""
from __future__ import annotations

import logging
import os

from fastapi import FastAPI

from services.common.clients.clickhouse import close_client
from services.common.clients.postgres import close_pool

from . import migrations
from .routers import admin, auth, investigation

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
log = logging.getLogger("api")

app = FastAPI(title="Mini UEBA — python-api", version="1.0")
app.include_router(auth.router)
app.include_router(investigation.router)
app.include_router(admin.router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.on_event("startup")
def _startup() -> None:
    if os.environ.get("API_RUN_MIGRATIONS", "1") == "1":
        try:
            migrations.run()
        except Exception as exc:  # noqa: BLE001
            log.warning("startup migrations incomplete: %s", exc)
    try:
        from . import scheduler
        scheduler.start()
    except Exception as exc:  # noqa: BLE001 — scheduler is best-effort, never block boot
        log.warning("retention scheduler not started: %s", exc)


@app.on_event("shutdown")
def _shutdown() -> None:
    close_client()
    close_pool()
