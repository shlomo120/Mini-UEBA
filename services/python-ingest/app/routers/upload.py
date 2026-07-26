"""File upload / import endpoints — the first-class, day-one workflow.

POST /api/v1/ingest/upload  (multipart) — proxied by php-web after auth.
GET  /api/v1/ingest/jobs/{job_id}       — poll import status.

Accepts XML (EVTX export), CLIXML, JSON/JSONL, CSV, and syslog .log files. The
format is auto-detected; an explicit ?parser= override is honored when a
connector pins one.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from .. import jobs
from ..deps import require_internal_token
from ..pipeline import ParserNotFound
from ..receivers.file_import import import_file

router = APIRouter(prefix="/api/v1/ingest", tags=["ingest"])


@router.post("/upload")
def upload(
    file: UploadFile = File(...),
    parser: Optional[str] = Form(default=None),
    tenant_id: str = Depends(require_internal_token),
) -> dict:
    content = file.file.read()
    if not content:
        raise HTTPException(status_code=400, detail="empty file")
    try:
        summary = import_file(
            tenant_id=tenant_id,
            filename=file.filename or "upload.dat",
            content=content,
            parser_name=parser,
        )
    except ParserNotFound as exc:
        raise HTTPException(status_code=415, detail=str(exc))
    return summary.__dict__


@router.get("/jobs/{job_id}")
def job_status(job_id: str, tenant_id: str = Depends(require_internal_token)) -> dict:
    job = jobs.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="job not found")
    return job
