"""SNMP trap intake over HTTP.

collector-snmp decodes SNMPv2c trap wire bytes (BER) into decoded-trap JSON and
POSTs it here, so normalization stays centralized in python-ingest (reusing the
snmp_trap_v2c parser). Internal-token authenticated; the collector runs inside the
trusted network.

POST /api/v1/ingest/snmp
Body: application/json — a single decoded-trap object, or a list of them.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

from .. import pipeline, writer
from ..deps import require_internal_token

router = APIRouter(prefix="/api/v1/ingest", tags=["ingest"])


@router.post("/snmp")
async def snmp(request: Request, tenant_id: str = Depends(require_internal_token)) -> dict:
    text = (await request.body()).decode("utf-8", "replace")
    if not text.strip():
        raise HTTPException(status_code=400, detail="empty body")
    parser = pipeline.resolve_parser("snmp", "snmp_json", parser_name="snmp_trap_v2c")
    raw_id = writer.store_raw(tenant_id, "snmp", "snmp_trap_v2c", text)
    peer_ip = request.client.host if request.client else None
    result = pipeline.normalize(
        text.encode("utf-8"), parser, tenant_id,
        pipeline.Lineage(raw_id=raw_id),
        meta={"peer_ip": peer_ip},
    )
    pipeline.persist(result, tenant_id, "snmp", parser.name)
    return {"accepted": result.ok, "rejected": result.failed, "deduped": result.deduped, "raw_id": raw_id}
