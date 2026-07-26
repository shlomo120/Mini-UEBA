"""Webhook / API JSON alert parser.

Accepts a flexible JSON alert from an external tool and maps common field name
variants onto the canonical model. A single object or a list of objects is
supported. Unknown fields are preserved in extracted_fields so nothing is lost.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Dict, Iterator, List, Optional

from .base import BaseParser, ParsedError, ParsedEvent, ParseOutcome

# Accept several common spellings for each canonical field.
_ALIASES = {
    "event_time": ["event_time", "timestamp", "time", "@timestamp", "eventTime", "created_at"],
    "severity": ["severity", "level", "priority", "sev"],
    "category": ["category", "type", "class", "event_type"],
    "title": ["title", "name", "rule", "signature", "summary"],
    "message": ["message", "description", "detail", "body", "text"],
    "host": ["host", "hostname", "computer", "device", "src_host", "host_name"],
    "user": ["user", "username", "account", "user_name", "subject"],
    "src_ip": ["src_ip", "source_ip", "sourceAddress", "srcip", "ip", "client_ip"],
    "dst_ip": ["dst_ip", "dest_ip", "destination_ip", "destinationAddress"],
    "event_id": ["event_id", "eventId", "id", "alert_id", "sid"],
}

_SEV_NORMALIZE = {
    "informational": "info", "information": "info", "info": "info", "notice": "info",
    "low": "low", "warning": "low", "warn": "low",
    "medium": "medium", "moderate": "medium",
    "high": "high", "error": "high", "err": "high",
    "critical": "critical", "crit": "critical", "fatal": "critical", "emergency": "critical",
}


def _first(d: Dict[str, Any], keys: List[str]) -> Optional[Any]:
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return None


def _norm_severity(val: Any) -> str:
    if val is None:
        return "info"
    if isinstance(val, (int, float)):
        # numeric scales: assume higher = worse, clamp to buckets
        n = int(val)
        return ["info", "low", "medium", "high", "critical"][min(max(n, 0), 4)] if n <= 4 else "critical"
    return _SEV_NORMALIZE.get(str(val).strip().lower(), "info")


def _norm_time(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, (int, float)):
        try:
            return datetime.fromtimestamp(float(val), tz=timezone.utc).isoformat()
        except (ValueError, OverflowError, OSError):
            return ""
    s = str(val).strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat()
    except ValueError:
        return ""


class WebhookJsonParser(BaseParser):
    name = "webhook_generic_json"
    version = "1.0.0"
    source_type = "webhook"
    source_subtype = "webhook_generic"
    payload_formats = ("json", "webhook_json")

    def parse(self, raw: bytes, meta: Optional[Dict] = None) -> Iterator[ParseOutcome]:
        text = raw.decode("utf-8", "replace").strip()
        try:
            doc = json.loads(text)
        except json.JSONDecodeError as exc:
            yield ParsedError(reason="invalid_json", raw_fragment=text[:400], detail={"error": str(exc)})
            return
        records = doc if isinstance(doc, list) else [doc]
        for idx, rec in enumerate(records):
            if not isinstance(rec, dict):
                yield ParsedError(reason="not_an_object", raw_fragment=json.dumps(rec)[:400], record_index=idx)
                continue
            yield ParsedEvent(self._map(rec, meta or {}))

    def _map(self, rec: Dict[str, Any], meta: Dict):
        vals = {canon: _first(rec, keys) for canon, keys in _ALIASES.items()}
        product = str(meta.get("product") or rec.get("product") or "generic_webhook")
        vendor = str(meta.get("vendor") or rec.get("vendor") or "generic")
        return self._new_event(
            event_time=_norm_time(vals["event_time"]),
            severity=_norm_severity(vals["severity"]),
            category=str(vals["category"]) if vals["category"] else "Alert",
            title=str(vals["title"]) if vals["title"] else "Webhook Alert",
            message=str(vals["message"]) if vals["message"] else None,
            host=str(vals["host"]) if vals["host"] else None,
            user=str(vals["user"]) if vals["user"] else None,
            src_ip=str(vals["src_ip"]) if vals["src_ip"] else None,
            dst_ip=str(vals["dst_ip"]) if vals["dst_ip"] else None,
            event_id=str(vals["event_id"]) if vals["event_id"] else None,
            vendor=vendor,
            product=product,
            provider=vendor,
            parser_confidence=0.8,
            raw_event=json.dumps(rec)[:8000],
            extracted_fields={k: v for k, v in rec.items() if not isinstance(v, (dict, list))},
        )
