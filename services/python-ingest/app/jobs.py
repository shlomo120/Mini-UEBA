"""PostgreSQL ingestion job tracking.

An import job records that a file arrived and what happened to it — never the
events themselves (those go to ClickHouse). State machine:
    pending -> processing -> completed | partial | failed
- completed: every record normalized cleanly.
- partial:   some records normalized, some went to the dead-letter path.
- failed:    nothing usable was produced (e.g. the file wasn't parseable at all).
The stored raw_id lets a failed/partial job be reprocessed from the retained raw
payload without the original upload.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Optional

from services.common.clients.postgres import cursor


@dataclass
class JobResult:
    job_id: str
    status: str
    events_ok: int
    events_failed: int
    events_deduped: int


def create_job(
    tenant_id: str,
    filename: str,
    file_size_bytes: int,
    source_type: str,
    parser_name: str,
    source_system_id: Optional[str] = None,
) -> str:
    job_id = str(uuid.uuid4())
    with cursor() as cur:
        cur.execute(
            """
            INSERT INTO file_import_jobs
                (id, tenant_id, source_system_id, filename, file_size_bytes,
                 status, source_type, parser_name, started_at)
            VALUES (%s, %s, %s, %s, %s, 'pending', %s, %s, now())
            """,
            (job_id, tenant_id, source_system_id, filename, file_size_bytes,
             source_type, parser_name),
        )
    return job_id


def mark_processing(job_id: str, raw_id: Optional[str]) -> None:
    with cursor() as cur:
        cur.execute(
            "UPDATE file_import_jobs SET status='processing', raw_id=%s, updated_at=now() WHERE id=%s",
            (raw_id, job_id),
        )


def finish_job(
    job_id: str, events_ok: int, events_failed: int, events_deduped: int,
    error_message: Optional[str] = None,
) -> str:
    if events_ok == 0 and events_failed > 0:
        status = "failed"
    elif events_failed > 0:
        status = "partial"
    else:
        status = "completed"
    with cursor() as cur:
        cur.execute(
            """
            UPDATE file_import_jobs
               SET status=%s, event_count=%s, events_ok=%s, events_failed=%s,
                   events_deduped=%s, error_message=%s, finished_at=now(), updated_at=now()
             WHERE id=%s
            """,
            (status, events_ok, events_ok, events_failed, events_deduped, error_message, job_id),
        )
    return status


def fail_job(job_id: str, error_message: str) -> None:
    with cursor() as cur:
        cur.execute(
            "UPDATE file_import_jobs SET status='failed', error_message=%s, "
            "finished_at=now(), updated_at=now() WHERE id=%s",
            (error_message[:2000], job_id),
        )


def get_job(job_id: str) -> Optional[dict]:
    with cursor() as cur:
        cur.execute(
            "SELECT id, tenant_id, filename, status, event_count, events_ok, "
            "events_failed, events_deduped, error_message, source_type, parser_name "
            "FROM file_import_jobs WHERE id=%s",
            (job_id,),
        )
        row = cur.fetchone()
        if not row:
            return None
        cols = ["id", "tenant_id", "filename", "status", "event_count", "events_ok",
                "events_failed", "events_deduped", "error_message", "source_type", "parser_name"]
        return dict(zip(cols, row))
