"""Collector heartbeat intake (Phase 3).

Collectors are dependency-light and have no DB driver — they POST a heartbeat
here, and python-ingest (which owns the Postgres connection) upserts it into
service_heartbeats. platform-health then reads a REAL liveness signal per
collector instead of inferring from event activity.
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from services.common.clients.postgres import cursor

from ..deps import require_internal_token

router = APIRouter()


class Heartbeat(BaseModel):
    service: str
    detail: dict = {}


@router.post("/internal/heartbeat")
def heartbeat(body: Heartbeat, _tenant: str = Depends(require_internal_token)) -> dict:
    """Upsert a collector heartbeat. Token-gated (internal callers only)."""
    with cursor() as cur:
        cur.execute(
            "INSERT INTO service_heartbeats (service, last_beat, detail) "
            "VALUES (%s, now(), %s) "
            "ON CONFLICT (service) DO UPDATE SET last_beat = now(), detail = EXCLUDED.detail",
            (body.service, json.dumps(body.detail)),
        )
    return {"ok": True}
