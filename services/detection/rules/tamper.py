"""Tamper / persistence family: X1 scheduled task created, X2 service installed,
X3 audit log cleared. Windows-specific."""
from __future__ import annotations

from typing import List

from ..models import Alert, RuleConfig
from ..rule_base import Rule, build_alert
from ..signals import actor, host, win


class ScheduledTaskCreated(Rule):
    code = "X1"
    name = "Scheduled Task Created"
    default_severity = "Medium"
    category = "Tamper"
    logic_type = "single_event"
    windows_only = True
    recommended_action = "Confirm the scheduled task is legitimate; check its action/command."

    def evaluate(self, events: List, cfg: RuleConfig, tenant_id: str) -> List[Alert]:
        out: List[Alert] = []
        for e in events:
            if win(e) != 4698:
                continue
            h = host(e) or "unknown-host"
            task = (getattr(e, "extracted_fields", {}) or {}).get("TaskName", "")
            out.append(build_alert(
                self, cfg, tenant_id=tenant_id, primary_type="host", primary_value=h,
                evidence_events=[e], affected_host=host(e), affected_user=actor(e),
                summary=f"Scheduled task created on {h}",
                evidence_summary=f"Scheduled task {task or ''} created (EventID 4698)".strip(),
            ))
        return out


class ServiceInstalled(Rule):
    code = "X2"
    name = "Service Installed"
    default_severity = "High"
    category = "Tamper"
    logic_type = "single_event"
    windows_only = True
    recommended_action = "Verify the service; new services are a common persistence vector."

    def evaluate(self, events: List, cfg: RuleConfig, tenant_id: str) -> List[Alert]:
        out: List[Alert] = []
        for e in events:
            if win(e) not in (7045, 4697):
                continue
            h = host(e) or "unknown-host"
            svc = (getattr(e, "extracted_fields", {}) or {}).get("ServiceName", "")
            out.append(build_alert(
                self, cfg, tenant_id=tenant_id, primary_type="host", primary_value=h,
                evidence_events=[e], affected_host=host(e), affected_user=actor(e),
                summary=f"Service installed on {h}" + (f": {svc}" if svc else ""),
                evidence_summary=f"New service {svc or ''} installed (EventID {win(e)})".strip(),
            ))
        return out


class AuditLogCleared(Rule):
    code = "X3"
    name = "Audit Log Cleared"
    default_severity = "Critical"
    category = "Tamper"
    logic_type = "single_event"
    windows_only = True
    base_confidence = 0.95
    recommended_action = "Treat as anti-forensics; investigate who cleared the log and why."

    def evaluate(self, events: List, cfg: RuleConfig, tenant_id: str) -> List[Alert]:
        out: List[Alert] = []
        for e in events:
            if win(e) not in (1102, 104):
                continue
            h = host(e) or "unknown-host"
            out.append(build_alert(
                self, cfg, tenant_id=tenant_id, primary_type="host", primary_value=h,
                evidence_events=[e], affected_host=host(e), affected_user=actor(e),
                summary=f"Audit log cleared on {h}",
                evidence_summary=f"Security/System audit log cleared (EventID {win(e)})",
            ))
        return out


RULES = [ScheduledTaskCreated(), ServiceInstalled(), AuditLogCleared()]
