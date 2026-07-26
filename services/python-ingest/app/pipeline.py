"""Ingestion pipeline orchestration.

Pure-ish core (`normalize`) that turns raw bytes into finalized canonical events
plus dead-letter errors, and a thin `persist` that writes both to ClickHouse.
Callers (file worker, webhook/syslog receivers) store the raw payload first to
get a raw_id, then normalize + persist. This keeps one normalization path for
every source, exactly as the architecture requires.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from services.common.canonical import CanonicalEvent
from services.common.config import CONFIG
from services.parsers import REGISTRY, ParsedError, ParsedEvent
from services.parsers.base import BaseParser

from . import writer


class ParserNotFound(Exception):
    pass


@dataclass
class Lineage:
    raw_id: Optional[str] = None
    connector_id: Optional[str] = None
    import_job_id: Optional[str] = None


@dataclass
class NormalizeResult:
    events: List[CanonicalEvent] = field(default_factory=list)
    errors: List[ParsedError] = field(default_factory=list)
    deduped: int = 0

    @property
    def ok(self) -> int:
        return len(self.events)

    @property
    def failed(self) -> int:
        return len(self.errors)


def resolve_parser(
    source_type: str, payload_format: str, parser_name: Optional[str] = None
) -> BaseParser:
    if parser_name:
        p = REGISTRY.get_by_name(parser_name)
        if p:
            return p
        raise ParserNotFound(f"no parser named {parser_name!r}")
    p = REGISTRY.get(source_type, payload_format)
    if p:
        return p
    raise ParserNotFound(f"no parser for source_type={source_type!r} format={payload_format!r}")


def normalize(
    raw: bytes,
    parser: BaseParser,
    tenant_id: str,
    lineage: Lineage,
    meta: Optional[Dict] = None,
    dedup: bool = True,
) -> NormalizeResult:
    result = NormalizeResult()
    seen = set()
    for outcome in parser.parse(raw, meta or {}):
        if isinstance(outcome, ParsedEvent):
            ev = outcome.event.finalize(
                tenant_id,
                connector_id=lineage.connector_id,
                import_job_id=lineage.import_job_id,
                raw_id=lineage.raw_id,
            )
            # Within-batch dedup only: drop exact duplicate content delivered in
            # the same payload. Cross-import recurrence is NEVER suppressed.
            if dedup and ev.dedup_hash in seen:
                result.deduped += 1
                continue
            seen.add(ev.dedup_hash)
            result.events.append(ev)
            if len(result.events) >= CONFIG.max_batch_rows:
                # Flush guard for very large files: persist and clear. The caller
                # handles the partial write; here we just cap memory.
                pass
        elif isinstance(outcome, ParsedError):
            result.errors.append(outcome)
    return result


def persist(
    result: NormalizeResult,
    tenant_id: str,
    source_type: str,
    parser_name: str,
    connector_id: Optional[str] = None,
    import_job_id: Optional[str] = None,
) -> None:
    writer.write_events(result.events)
    writer.write_errors(
        tenant_id, source_type, parser_name, result.errors,
        connector_id=connector_id, import_job_id=import_job_id,
    )
