"""File import worker — the legacy-compatible "upload a log and start
investigating" flow, now server-side.

Sniffs the file format (so the analyst doesn't have to say what it is), creates
a tracked import job, preserves the raw payload, normalizes to ClickHouse, and
records the outcome. Returns a summary the UI shows right after upload — the same
instant feedback the current single-file tool gives.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Optional

from services.parsers import REGISTRY, sniff

from .. import jobs, pipeline, writer


@dataclass
class ImportSummary:
    job_id: str
    status: str
    filename: str
    source_type: str
    source_subtype: str
    parser_name: str
    events_ok: int
    events_failed: int
    events_deduped: int
    raw_id: str


def import_file(
    tenant_id: str,
    filename: str,
    content: bytes,
    parser_name: Optional[str] = None,
    source_type_override: Optional[str] = None,
    payload_format_override: Optional[str] = None,
) -> ImportSummary:
    # 1. Decide how to parse. Precedence: explicit parser name > explicit
    #    source/format override > confidence-based auto-selection > sniff fallback.
    if parser_name:
        parser = pipeline.resolve_parser("", "", parser_name)
        payload_format = parser.payload_formats[0] if parser.payload_formats else ""
    elif source_type_override or payload_format_override:
        st, fmt = sniff(filename, content[:4096])
        st = source_type_override or st
        fmt = payload_format_override or fmt
        parser = pipeline.resolve_parser(st, fmt)
        payload_format = fmt
    else:
        parser, match = REGISTRY.select(filename, content)
        if parser is None:
            st, fmt = sniff(filename, content[:4096])
            parser = pipeline.resolve_parser(st, fmt)
            payload_format = fmt
        else:
            payload_format = match.payload_format or (
                parser.payload_formats[0] if parser.payload_formats else ""
            )
    source_type = parser.source_type

    # 2. Create the job up front so even a total failure is recorded (no silent loss).
    job_id = jobs.create_job(
        tenant_id, filename, len(content), source_type, parser.name,
    )
    try:
        # 3. Preserve raw, then normalize with full lineage.
        raw_id = writer.store_raw(
            tenant_id, source_type, payload_format,
            content.decode("utf-8", "replace"), import_job_id=job_id,
        )
        jobs.mark_processing(job_id, raw_id)
        result = pipeline.normalize(
            content, parser, tenant_id,
            pipeline.Lineage(raw_id=raw_id, import_job_id=job_id),
        )
        pipeline.persist(result, tenant_id, source_type, parser.name, import_job_id=job_id)
        status = jobs.finish_job(job_id, result.ok, result.failed, result.deduped)
        return ImportSummary(
            job_id=job_id, status=status, filename=filename,
            source_type=source_type, source_subtype=parser.source_subtype,
            parser_name=parser.name, events_ok=result.ok,
            events_failed=result.failed, events_deduped=result.deduped, raw_id=raw_id,
        )
    except Exception as exc:  # noqa: BLE001 — record the failure, never lose the job
        jobs.fail_job(job_id, f"{type(exc).__name__}: {exc}")
        raise
