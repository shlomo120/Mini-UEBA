"""Canonical event model — the Python representation of
contracts/schemas/canonical-event.schema.v2.json (schema_version 2.0).

Parsers produce partially-filled CanonicalEvent objects (the fields they can
extract). The ingest pipeline then calls `finalize()` to fill identity, timing,
lineage, and the entity/correlation pivot keys before the row is written.

The correlation_keys grammar is exactly the current tool's runCorrelation()
pivot vocabulary — user / ip / host / eventid — and must not drift.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .ids import dedup_hash, new_event_uid

SCHEMA_VERSION = "2.0"

# Ingestion channels (closed enum — see canonical-event.schema.v2.json).
SOURCE_TYPES = {"file_import", "webhook", "syslog", "snmp", "windows_wec", "agent"}

SEVERITIES = {"info", "low", "medium", "high", "critical"}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class CanonicalEvent:
    # --- identity / lineage (mostly filled by finalize) ---
    schema_version: str = SCHEMA_VERSION
    event_uid: str = ""
    tenant_id: str = ""

    # --- source taxonomy ---
    source_type: str = ""          # ingestion channel
    source_subtype: str = ""       # semantic log kind (open vocabulary)
    vendor: str = "generic"
    product: str = "generic"

    # --- timing ---
    event_time: str = ""           # ISO8601; when it happened at the source
    ingest_time: str = ""          # ISO8601; filled by finalize
    source_received_time: Optional[str] = None

    # --- classification ---
    severity: str = "info"
    category: Optional[str] = None
    title: Optional[str] = None
    message: Optional[str] = None

    # --- entities ---
    host: Optional[str] = None
    user: Optional[str] = None
    target_user: Optional[str] = None
    src_ip: Optional[str] = None
    dst_ip: Optional[str] = None

    # --- source-native codes ---
    event_id: Optional[str] = None
    windows_event_id: Optional[int] = None
    channel: Optional[str] = None
    provider: Optional[str] = None

    # --- process context (forward-looking, Sysmon/4688) ---
    process_name: Optional[str] = None
    command_line: Optional[str] = None
    logon_type: Optional[str] = None
    auth_package: Optional[str] = None

    # --- parser provenance ---
    parser_name: str = ""
    parser_version: str = ""
    parser_confidence: Optional[float] = None

    # --- ingestion lineage ---
    connector_id: Optional[str] = None
    import_job_id: Optional[str] = None
    raw_id: Optional[str] = None

    # --- fidelity ---
    raw_event: str = ""
    normalized_json: str = ""
    extracted_fields: Dict[str, Any] = field(default_factory=dict)

    # --- pivots ---
    entity_keys: List[str] = field(default_factory=list)
    correlation_keys: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)

    # internal only (not persisted as a column of its own name)
    dedup_hash: str = ""

    def _eventid_for_pivot(self) -> Optional[str]:
        if self.windows_event_id is not None:
            return str(self.windows_event_id)
        return self.event_id

    def build_keys(self) -> None:
        """Populate entity_keys and correlation_keys from the resolved fields.

        entity_keys drive the Users/entity view (user/host/ip).
        correlation_keys drive the correlation panel (user/ip/host/eventid) —
        the exact vocabulary the current tool uses.
        """
        ent: List[str] = []
        corr: List[str] = []
        if self.user:
            ent.append(f"user:{self.user}")
            corr.append(f"user:{self.user}")
        if self.host:
            ent.append(f"host:{self.host}")
            corr.append(f"host:{self.host}")
        if self.src_ip:
            ent.append(f"ip:{self.src_ip}")
            corr.append(f"ip:{self.src_ip}")
        eid = self._eventid_for_pivot()
        if eid:
            corr.append(f"eventid:{eid}")
        # Preserve any keys a parser set explicitly, then add derived ones.
        self.entity_keys = list(dict.fromkeys([*self.entity_keys, *ent]))
        self.correlation_keys = list(dict.fromkeys([*self.correlation_keys, *corr]))

    def finalize(
        self,
        tenant_id: str,
        *,
        connector_id: Optional[str] = None,
        import_job_id: Optional[str] = None,
        raw_id: Optional[str] = None,
    ) -> "CanonicalEvent":
        self.tenant_id = tenant_id
        self.connector_id = connector_id
        self.import_job_id = import_job_id
        self.raw_id = raw_id
        if not self.event_uid:
            self.event_uid = new_event_uid()
        if not self.ingest_time:
            self.ingest_time = _now_iso()
        if not self.event_time:
            self.event_time = self.ingest_time
        if self.severity not in SEVERITIES:
            self.severity = "info"
        self.build_keys()
        if not self.normalized_json:
            self.normalized_json = json.dumps(self.extracted_fields, default=str)
        self.dedup_hash = dedup_hash(
            self.tenant_id,
            self.source_type,
            self.event_time,
            self._eventid_for_pivot(),
            self.host,
            self.user,
            self.message,
        )
        return self
