"""Connector management service.

CRUD over source_systems (+ credential metadata in connector_credentials), health
aggregation, and the test-event framework. The test-event path runs a payload
through the real parser registry and returns the normalized preview WITHOUT
storing anything — so an admin can confirm "this is how my data will look" before
turning a source on.
"""
from __future__ import annotations

import json
import uuid
from typing import Dict, List, Optional

from ..db import ch_query, pg_exec, pg_query
from .health import compute_status, is_live
from .samples import sample_for

# connector source_type (Postgres) -> parser source_type hint / payload format.
_PARSER_HINT = {
    "file_upload": ("file_import", None),   # format sniffed from content
    "windows_wec": ("file_import", "xml"),
    "sysmon": ("file_import", "xml"),
    "syslog": ("syslog", "syslog"),
    "webhook": ("webhook", "json"),
    "snmp": ("snmp", "snmp_json"),
}


def list_connectors(tenant_id: str) -> List[Dict]:
    rows = pg_query(
        """
        SELECT s.id, s.name, s.label, s.source_type, s.vendor, s.product, s.enabled,
               s.parser_profile_id, s.tags, s.rate_limit_per_min, s.config,
               s.created_at, s.updated_at,
               p.parser_name,
               h.status AS health_status, h.last_event_at, h.events_last_hour,
               h.error_count_last_hour, h.events_last_24h, h.noisy, h.last_error
          FROM source_systems s
          LEFT JOIN parser_profiles p ON p.id = s.parser_profile_id
          LEFT JOIN source_health h ON h.source_system_id = s.id
         WHERE s.tenant_id = %s
         ORDER BY s.created_at DESC
        """,
        (tenant_id,),
    )
    return [_with_health(r) for r in rows]


def get_connector(tenant_id: str, connector_id: str) -> Optional[Dict]:
    rows = pg_query(
        """
        SELECT s.*, p.parser_name,
               h.status AS health_status, h.last_event_at, h.events_last_hour,
               h.error_count_last_hour, h.events_last_24h, h.noisy, h.last_error
          FROM source_systems s
          LEFT JOIN parser_profiles p ON p.id = s.parser_profile_id
          LEFT JOIN source_health h ON h.source_system_id = s.id
         WHERE s.tenant_id = %s AND s.id = %s
        """,
        (tenant_id, connector_id),
    )
    if not rows:
        return None
    conn = _with_health(rows[0])
    conn["credentials"] = pg_query(
        "SELECT id, credential_type, secret_ref, metadata, rotated_at, expires_at "
        "FROM connector_credentials WHERE source_system_id = %s",
        (connector_id,),
    )
    return conn


def _with_health(row: Dict) -> Dict:
    status = compute_status(
        last_event_at=row.get("last_event_at"),
        events_last_hour=row.get("events_last_hour") or 0,
        error_count_last_hour=row.get("error_count_last_hour") or 0,
        is_live=is_live(row.get("source_type", "")),
    )
    row["health"] = {**status, "last_event_at": row.get("last_event_at"),
                     "events_last_hour": row.get("events_last_hour") or 0,
                     "events_last_24h": row.get("events_last_24h") or 0,
                     "last_error": row.get("last_error")}
    return row


def create_connector(tenant_id: str, data: Dict, created_by: Optional[str] = None) -> str:
    cid = str(uuid.uuid4())
    pg_exec(
        """
        INSERT INTO source_systems
            (id, tenant_id, source_type, name, label, vendor, product,
             config, parser_profile_id, tags, rate_limit_per_min, sample_payload,
             enabled, created_by)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """,
        (cid, tenant_id, data["source_type"], data["name"], data.get("label"),
         data.get("vendor"), data.get("product"),
         json.dumps(data.get("config") or {}), data.get("parser_profile_id"),
         data.get("tags") or [], data.get("rate_limit_per_min"),
         data.get("sample_payload"), data.get("enabled", True), created_by),
    )
    pg_exec("INSERT INTO source_health (source_system_id, status) VALUES (%s,'unknown') "
            "ON CONFLICT (source_system_id) DO NOTHING", (cid,))
    if data.get("secret_ref"):
        _upsert_credential(cid, data)
    return cid


def update_connector(tenant_id: str, connector_id: str, data: Dict) -> None:
    pg_exec(
        """
        UPDATE source_systems
           SET name=COALESCE(%s,name), label=COALESCE(%s,label),
               vendor=COALESCE(%s,vendor), product=COALESCE(%s,product),
               config=COALESCE(%s,config), parser_profile_id=COALESCE(%s,parser_profile_id),
               tags=COALESCE(%s,tags), rate_limit_per_min=COALESCE(%s,rate_limit_per_min),
               sample_payload=COALESCE(%s,sample_payload), updated_at=now()
         WHERE tenant_id=%s AND id=%s
        """,
        (data.get("name"), data.get("label"), data.get("vendor"), data.get("product"),
         json.dumps(data["config"]) if data.get("config") is not None else None,
         data.get("parser_profile_id"), data.get("tags"), data.get("rate_limit_per_min"),
         data.get("sample_payload"), tenant_id, connector_id),
    )
    if data.get("secret_ref"):
        _upsert_credential(connector_id, data)


def set_enabled(tenant_id: str, connector_id: str, enabled: bool) -> None:
    pg_exec("UPDATE source_systems SET enabled=%s, updated_at=now() WHERE tenant_id=%s AND id=%s",
            (enabled, tenant_id, connector_id))


def delete_connector(tenant_id: str, connector_id: str) -> None:
    pg_exec("DELETE FROM source_systems WHERE tenant_id=%s AND id=%s", (tenant_id, connector_id))


def _upsert_credential(connector_id: str, data: Dict) -> None:
    pg_exec(
        """
        INSERT INTO connector_credentials (source_system_id, credential_type, secret_ref, metadata)
        VALUES (%s,%s,%s,%s)
        """,
        (connector_id, data.get("credential_type", "shared_secret"),
         data["secret_ref"], json.dumps(data.get("credential_metadata") or {})),
    )


# --- test-event framework ---------------------------------------------------

def test_event(source_type: str, payload: str, parser_name: Optional[str] = None) -> Dict:
    """Normalize a payload through the real parsers and return a preview. Never
    stores anything. This is the connector 'test event' / sample-preview path."""
    from services.parsers import REGISTRY, ParsedEvent, ParsedError, sniff
    from services.common.canonical import CanonicalEvent  # noqa: F401 (parser builds these)

    raw = payload.encode("utf-8")
    parser = None
    if parser_name:
        parser = REGISTRY.get_by_name(parser_name)
    if parser is None:
        hint = _PARSER_HINT.get(source_type, ("webhook", "json"))
        if hint[0] == "file_import":
            st, fmt = sniff("payload", raw[:4096])
            parser = REGISTRY.get(st, fmt)
        else:
            parser = REGISTRY.get(hint[0], hint[1])
    if parser is None:
        return {"ok": False, "error": f"no parser for source_type={source_type}"}

    events, errors = [], []
    for outcome in parser.parse(raw, {}):
        if isinstance(outcome, ParsedEvent):
            ev = outcome.event.finalize("preview-tenant")
            events.append({
                "event_time": ev.event_time, "source_type": ev.source_type,
                "source_subtype": ev.source_subtype, "severity": ev.severity,
                "category": ev.category, "title": ev.title, "host": ev.host,
                "user": ev.user, "src_ip": ev.src_ip, "dst_ip": ev.dst_ip,
                "event_id": ev.event_id, "windows_event_id": ev.windows_event_id,
                "entity_keys": ev.entity_keys, "correlation_keys": ev.correlation_keys,
                "message": ev.message,
            })
        elif isinstance(outcome, ParsedError):
            errors.append({"reason": outcome.reason, "fragment": outcome.raw_fragment[:200]})

    return {"ok": len(events) > 0, "parser": parser.name, "normalized": events,
            "errors": errors, "event_count": len(events), "error_count": len(errors)}


def sample_payload(source_type: str) -> str:
    return sample_for(source_type)
