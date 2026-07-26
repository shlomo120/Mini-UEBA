"""ClickHouse writer — the only place event-scale rows are persisted.

Three destinations:
  - raw_events:        original payload, retained for traceability/reprocessing.
  - normalized_events: canonical events (the working set for all views).
  - ingest_errors:     dead-letter rows for records that failed to parse.

Every ingested unit is traceable: normalized_events.raw_id -> raw_events.raw_id,
and both carry import_job_id / connector_id back to Postgres.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from services.common.canonical import CanonicalEvent
from services.common.clients.clickhouse import get_client
from services.common.ids import new_raw_id
from services.parsers.base import ParsedError

# Column order for normalized_events inserts. Must match the base schema plus the
# v2 columns added by migrations.py.
_NORM_COLUMNS = [
    "tenant_id", "event_uid", "raw_id", "source_type", "source_subtype",
    "vendor", "product", "parser_name", "parser_version", "parser_confidence",
    "event_time", "ingest_time", "source_received_time",
    "severity", "category", "title", "message",
    "host", "user", "target_user", "src_ip", "dst_ip",
    "event_id", "windows_event_id", "channel", "provider",
    "process_name", "command_line", "logon_type", "auth_package",
    "raw_event", "normalized_json", "extracted_fields_json",
    "entity_keys", "correlation_keys", "tags",
    "connector_id", "import_job_id", "dedup_hash", "schema_version",
]

# The physical table has extracted_fields folded into normalized_json in the base
# schema; we store the curated extracted_fields as its own JSON string column only
# if present. To stay aligned with the base table we DO NOT insert a separate
# extracted_fields column — it is embedded in normalized_json. So drop it here.
_NORM_DB_COLUMNS = [c for c in _NORM_COLUMNS if c != "extracted_fields_json"]


def _dt(iso: Optional[str]):
    if not iso:
        return None
    try:
        s = iso.replace("Z", "+00:00")
        return datetime.fromisoformat(s).astimezone(timezone.utc)
    except ValueError:
        return None


def store_raw(
    tenant_id: str,
    source_type: str,
    payload_format: str,
    payload: str,
    connector_id: Optional[str] = None,
    import_job_id: Optional[str] = None,
) -> str:
    raw_id = new_raw_id()
    client = get_client()
    now = datetime.now(timezone.utc)
    client.insert(
        "ueba.raw_events",
        [[
            tenant_id, raw_id, connector_id or "", source_type, payload_format,
            now, now, import_job_id, payload,
        ]],
        column_names=[
            "tenant_id", "raw_id", "source_system_id", "source_type",
            "payload_format", "ingest_time", "received_at", "file_import_job_id", "payload",
        ],
    )
    return raw_id


def write_events(events: List[CanonicalEvent]) -> int:
    if not events:
        return 0
    client = get_client()
    rows = []
    for e in events:
        # Fold curated extracted_fields into normalized_json for storage parity
        # with the base schema, keeping a single JSON blob column.
        norm = e.normalized_json
        if e.extracted_fields:
            try:
                merged = json.loads(norm) if norm else {}
            except json.JSONDecodeError:
                merged = {}
            merged.setdefault("_extracted", e.extracted_fields)
            norm = json.dumps(merged, default=str)
        rows.append([
            e.tenant_id, e.event_uid, e.raw_id, e.source_type, e.source_subtype,
            e.vendor, e.product, e.parser_name, e.parser_version, e.parser_confidence,
            _dt(e.event_time), _dt(e.ingest_time), _dt(e.source_received_time),
            e.severity, e.category or "", e.title or "", e.message or "",
            e.host or "", e.user or "", e.target_user or "", e.src_ip or "", e.dst_ip or "",
            e.event_id or "", e.windows_event_id, e.channel or "", e.provider or "",
            e.process_name or "", e.command_line or "", e.logon_type or "", e.auth_package or "",
            e.raw_event or "", norm,
            e.entity_keys, e.correlation_keys, e.tags,
            e.connector_id or "", e.import_job_id or "", e.dedup_hash, e.schema_version,
        ])
    client.insert("ueba.normalized_events", rows, column_names=_NORM_DB_COLUMNS)
    return len(rows)


def write_errors(
    tenant_id: str,
    source_type: str,
    parser_name: str,
    errors: List[ParsedError],
    connector_id: Optional[str] = None,
    import_job_id: Optional[str] = None,
) -> int:
    if not errors:
        return 0
    client = get_client()
    now = datetime.now(timezone.utc)
    rows = []
    for err in errors:
        rows.append([
            tenant_id, "err_" + uuid.uuid4().hex, import_job_id or "", connector_id or "",
            source_type, parser_name, err.reason,
            err.record_index if err.record_index is not None else -1,
            err.raw_fragment or "", json.dumps(err.detail, default=str), now,
        ])
    client.insert(
        "ueba.ingest_errors", rows,
        column_names=[
            "tenant_id", "error_id", "import_job_id", "connector_id", "source_type",
            "parser_name", "reason", "record_index", "raw_fragment", "detail", "ingest_time",
        ],
    )
    return len(rows)
