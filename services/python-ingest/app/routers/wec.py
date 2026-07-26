"""Windows Event Forwarding (WEC) intake over HTTP (Phase 3).

This is the completed ingest+normalize SEAM for WEC. A WS-Man/WEF subscription
reader (running on a Windows host — the still-blocked piece) forwards each
collected event as EVTX XML to this endpoint; it is normalized by the existing
evtx_xml parser and tagged source_type='windows_wec' so it's distinguishable from
a manual file import and attributable to the WEC collector.

The EVTX-XML format here is identical to what the file-upload path accepts, so
this seam is fully validatable without a Windows host (post a sample EVTX XML).
Only the live WS-Man subscription reader remains environment-blocked.

POST /api/v1/ingest/wec
Body: application/xml — one or more <Event> elements (EVTX XML / ForwardedEvents).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

from .. import pipeline, writer
from ..deps import require_internal_token

router = APIRouter(prefix="/api/v1/ingest", tags=["ingest"])


@router.post("/wec")
async def wec(request: Request, tenant_id: str = Depends(require_internal_token)) -> dict:
    text = (await request.body()).decode("utf-8", "replace")
    if not text.strip():
        raise HTTPException(status_code=400, detail="empty body")
    parser = pipeline.resolve_parser("file_import", "evtx_xml", parser_name="evtx_xml")
    raw_id = writer.store_raw(tenant_id, "windows_wec", "evtx_xml", text)
    result = pipeline.normalize(text.encode("utf-8"), parser, tenant_id,
                               pipeline.Lineage(raw_id=raw_id))
    # Tag as live WEC-collected (not a manual file import), so it shows under the
    # windows_wec source and the WEC collector rather than under file uploads.
    for ev in result.events:
        ev.source_type = "windows_wec"
    pipeline.persist(result, tenant_id, "windows_wec", parser.name)
    return {"accepted": result.ok, "rejected": result.failed, "deduped": result.deduped,
            "raw_id": raw_id}
