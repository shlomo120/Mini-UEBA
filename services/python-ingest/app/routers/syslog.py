"""Syslog intake over HTTP.

The syslog collector (UDP/TCP listener) forwards received lines here in small
batches, so normalization stays centralized in python-ingest rather than being
duplicated in the collector. Authenticated with the internal token (the
collector runs inside the trusted network).

POST /api/v1/ingest/syslog
Body: text/plain (newline-separated lines) OR JSON {"lines": [...], "peer_ip": "..."}.
"""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from .. import pipeline, writer
from ..deps import require_internal_token

router = APIRouter(prefix="/api/v1/ingest", tags=["ingest"])


class SyslogBatch(BaseModel):
    lines: List[str]
    peer_ip: Optional[str] = None
    peer_host: Optional[str] = None


@router.post("/syslog")
async def syslog(request: Request, tenant_id: str = Depends(require_internal_token)) -> dict:
    ctype = request.headers.get("content-type", "")
    peer_ip = None
    peer_host = None
    if ctype.startswith("application/json"):
        batch = SyslogBatch.model_validate_json(await request.body())
        text = "\n".join(batch.lines)
        peer_ip, peer_host = batch.peer_ip, batch.peer_host
    else:
        text = (await request.body()).decode("utf-8", "replace")
    if not text.strip():
        raise HTTPException(status_code=400, detail="empty body")

    parser = pipeline.resolve_parser("syslog", "syslog")
    raw_id = writer.store_raw(tenant_id, "syslog", "syslog", text)
    result = pipeline.normalize(
        text.encode("utf-8"), parser, tenant_id,
        pipeline.Lineage(raw_id=raw_id),
        meta={"peer_ip": peer_ip, "peer_host": peer_host},
    )
    pipeline.persist(result, tenant_id, "syslog", parser.name)
    return {"accepted": result.ok, "rejected": result.failed, "deduped": result.deduped, "raw_id": raw_id}
