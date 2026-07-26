"""Alert model: v2 shape, required fields, deprecated aliases, evidence bundle."""
from __future__ import annotations

from services.detection.engine import DetectionEngine
from services.detection.evidence import build_alert_detail
from services.detection.seed_scenarios import scenarios, TENANT

_REQUIRED = [
    "schema_version", "alert_id", "tenant_id", "rule_code", "rule_name", "severity",
    "confidence", "status", "first_seen", "last_seen", "created_at", "updated_at",
    "primary_entity_type", "primary_entity_value", "summary", "evidence_summary",
    "recommended_action", "matching_event_ids", "evidence_count", "entity_keys",
    "correlation_keys",
]


def _one_alert():
    return DetectionEngine().run(scenarios()["brute_force"]["events"], TENANT)[0]


def test_to_dict_has_required_fields():
    d = _one_alert().to_dict()
    for k in _REQUIRED:
        assert k in d, f"missing required field {k}"
    assert d["schema_version"] == "2.0"
    assert 0.0 <= d["confidence"] <= 1.0
    assert d["evidence_count"] == len(d["matching_event_ids"])


def test_deprecated_aliases_emitted():
    d = _one_alert().to_dict()
    assert d["id"] == d["alert_id"]
    assert d["affected_ip"] == d["src_ip"]
    assert d["event_count"] == d["evidence_count"]


def test_disposition_default_open():
    assert _one_alert().to_dict()["disposition"] == "open"
    assert _one_alert().to_dict(disposition="investigating")["disposition"] == "investigating"


def test_alert_detail_bundle_orders_evidence():
    a = _one_alert()
    detail = build_alert_detail(a)
    assert detail["evidence_count"] == len(a.evidence)
    offsets = [r["time_offset_seconds"] for r in detail["evidence"]]
    assert offsets == sorted(offsets)                 # chronological
    assert any(r["role"] == "anchor" for r in detail["evidence"])
