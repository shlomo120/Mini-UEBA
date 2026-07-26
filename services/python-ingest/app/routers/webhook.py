"""Webhook / API JSON alert intake.

POST /api/v1/ingest/webhook — authenticated with an API key. The raw JSON body
is preserved, validated, normalized, and written to ClickHouse. A single object
or an array of objects is accepted.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

from .. import pipeline, writer
from ..deps import WebhookAuth, require_webhook_key

router = APIRouter(prefix="/api/v1/ingest", tags=["ingest"])


@router.post("/webhook")
async def webhook(request: Request, auth: WebhookAuth = Depends(require_webhook_key)) -> dict:
    body = await request.body()
    if not body:
        raise HTTPException(status_code=400, detail="empty body")

    parser = pipeline.resolve_parser("webhook", "json")
    raw_id = writer.store_raw(
        auth.tenant_id, "webhook", "json",
        body.decode("utf-8", "replace"), connector_id=auth.connector_id,
    )
    result = pipeline.normalize(
        body, parser, auth.tenant_id,
        pipeline.Lineage(raw_id=raw_id, connector_id=auth.connector_id),
    )
    pipeline.persist(result, auth.tenant_id, "webhook", parser.name, connector_id=auth.connector_id)
    if result.ok == 0 and result.failed > 0:
        raise HTTPException(status_code=422, detail={
            "message": "no valid events", "errors": [e.reason for e in result.errors],
        })
    return {
        "accepted": result.ok,
        "rejected": result.failed,
        "deduped": result.deduped,
        "raw_id": raw_id,
    }
