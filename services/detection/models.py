"""Alert + evidence + rule-config models.

Alert.to_dict() emits exactly the shape of contracts/schemas/alert.schema.v2.json
(plus the documented deprecated aliases), so python-api can return engine output
straight to the UI. Evidence is first-class: every alert knows the concrete
events that support it, with an anchor/supporting role — that is what keeps
alerts explainable and evidence-based.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .timeutil import now_iso

SEVERITY_RANK = {"Low": 1, "Medium": 2, "High": 3, "Critical": 4}


@dataclass
class RuleConfig:
    """Per-tenant rule settings — mirrors PostgreSQL rule_configurations and the
    current tool's getDefaultSettings() entries."""
    enabled: bool = True
    threshold: Optional[int] = None
    window_minutes: Optional[int] = None
    severity_override: Optional[str] = None
    extra: Dict = field(default_factory=dict)


@dataclass
class Evidence:
    event_uid: str
    event_time: str
    role: str            # "anchor" | "supporting"
    event_id: str
    title: str
    source_type: str

    def to_dict(self) -> Dict:
        return {
            "event_uid": self.event_uid,
            "event_time": self.event_time,
            "role": self.role,
            "event_id": self.event_id,
            "title": self.title,
            "source_type": self.source_type,
        }


@dataclass
class Alert:
    tenant_id: str
    rule_code: str
    rule_name: str
    severity: str                       # Low|Medium|High|Critical
    confidence: float
    first_seen: str
    last_seen: str
    primary_entity_type: str            # user|host|ip
    primary_entity_value: str
    summary: str
    evidence_summary: str
    recommended_action: str
    evidence: List[Evidence]
    source_types: List[str]
    affected_user: Optional[str] = None
    affected_host: Optional[str] = None
    src_ip: Optional[str] = None
    dst_ip: Optional[str] = None
    entity_keys: List[str] = field(default_factory=list)
    correlation_keys: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)
    rule_id: Optional[str] = None
    status: str = "active"              # engine lifecycle (active|resolved|expired)

    @property
    def alert_id(self) -> str:
        """Deterministic id from tenant+rule+primary entity, so re-runs upsert
        (and multiple firings for the same entity/rule group into one alert)."""
        basis = f"{self.tenant_id}|{self.rule_code}|{self.primary_entity_type}:{self.primary_entity_value}"
        return "det_" + hashlib.sha1(basis.encode()).hexdigest()[:16]

    @property
    def matching_event_ids(self) -> List[str]:
        return [e.event_uid for e in self.evidence]

    def to_dict(self, disposition: str = "open") -> Dict:
        d = {
            "schema_version": "2.0",
            "alert_id": self.alert_id,
            "tenant_id": self.tenant_id,
            "rule_id": self.rule_id,
            "rule_code": self.rule_code,
            "rule_name": self.rule_name,
            "severity": self.severity,
            "confidence": round(self.confidence, 2),
            "status": self.status,
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
            "created_at": now_iso(),
            "updated_at": now_iso(),
            "source_types": self.source_types,
            "source_count": len(set(self.source_types)),
            "primary_entity_type": self.primary_entity_type,
            "primary_entity_value": self.primary_entity_value,
            "affected_user": self.affected_user,
            "affected_host": self.affected_host,
            "src_ip": self.src_ip,
            "dst_ip": self.dst_ip,
            "summary": self.summary,
            "evidence_summary": self.evidence_summary,
            "recommended_action": self.recommended_action,
            "matching_event_ids": self.matching_event_ids,
            "evidence_count": len(self.evidence),
            "entity_keys": self.entity_keys,
            "correlation_keys": self.correlation_keys,
            "tags": self.tags,
            "disposition": disposition,
            "assigned_to": None,
            "latest_note": None,
            "notes_count": 0,
            # deprecated aliases (see legacy-parity-mapping.md §6)
            "id": self.alert_id,
            "affected_ip": self.src_ip,
            "event_count": len(self.evidence),
        }
        return d
