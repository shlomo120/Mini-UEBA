"""Privilege-family rules: P1 privilege escalation, P2 new admin account,
P3 account created, P4 password reset. All Windows-specific."""
from __future__ import annotations

from collections import defaultdict
from typing import List

from ..models import Alert, RuleConfig
from ..rule_base import Rule, build_alert
from ..signals import actor, host, source_ip, win
from ..timeutil import event_dt, sorted_by_time


class PrivilegeEscalation(Rule):
    code = "P1"
    name = "Privilege Escalation"
    default_severity = "Critical"
    category = "Privilege Escalation"
    logic_type = "sequence"
    windows_only = True
    base_confidence = 0.85
    recommended_action = "Verify the account should hold these privileges; investigate the session."

    def default_config(self) -> RuleConfig:
        return RuleConfig(extra={"window_seconds": 30})

    def evaluate(self, events: List, cfg: RuleConfig, tenant_id: str) -> List[Alert]:
        wsec = cfg.extra.get("window_seconds", 30)
        logons = sorted_by_time([e for e in events if win(e) == 4624])
        out: List[Alert] = []
        for e in events:
            if win(e) != 4672:
                continue
            u = actor(e) or getattr(e, "user", None)
            te = event_dt(e)
            if not u or te is None:
                continue
            prior = [l for l in logons
                     if (actor(l) or getattr(l, "user", None)) == u
                     and event_dt(l) is not None
                     and 0 <= (te - event_dt(l)).total_seconds() <= wsec]
            if prior:
                out.append(build_alert(
                    self, cfg, tenant_id=tenant_id, primary_type="user", primary_value=u,
                    evidence_events=[prior[-1], e], anchor=e,
                    affected_user=u, affected_host=host(e), src_ip=source_ip(e),
                    summary=f"Privilege escalation for {u}",
                    evidence_summary=f"Special privileges (4672) assigned to {u} within {wsec}s of logon (4624)",
                ))
        return out


class NewAdminAccount(Rule):
    code = "P2"
    name = "New Admin Account"
    default_severity = "High"
    category = "Account Management"
    logic_type = "single_event"
    windows_only = True
    recommended_action = "Confirm the group membership change was authorized."

    _GROUP_ADD = {4728, 4732, 4756}

    def evaluate(self, events: List, cfg: RuleConfig, tenant_id: str) -> List[Alert]:
        out: List[Alert] = []
        for e in events:
            if win(e) not in self._GROUP_ADD:
                continue
            member = getattr(e, "target_user", None) or getattr(e, "user", None) or "unknown"
            group = (getattr(e, "extracted_fields", {}) or {}).get("TargetGroupName") \
                or (getattr(e, "extracted_fields", {}) or {}).get("GroupName") or "a privileged group"
            out.append(build_alert(
                self, cfg, tenant_id=tenant_id, primary_type="user", primary_value=member,
                evidence_events=[e], affected_user=member, affected_host=host(e),
                summary=f"{member} added to {group}",
                evidence_summary=f"{member} added to security group {group} (EventID {win(e)})",
            ))
        return out


class AccountCreated(Rule):
    code = "P3"
    name = "Account Created"
    default_severity = "Medium"
    category = "Account Management"
    logic_type = "single_event"
    windows_only = True
    recommended_action = "Confirm the new account is expected."

    def evaluate(self, events: List, cfg: RuleConfig, tenant_id: str) -> List[Alert]:
        out: List[Alert] = []
        for e in events:
            if win(e) != 4720:
                continue
            target = getattr(e, "target_user", None) or "unknown"
            out.append(build_alert(
                self, cfg, tenant_id=tenant_id, primary_type="user", primary_value=target,
                evidence_events=[e], affected_user=target, affected_host=host(e),
                summary=f"User account created: {target}",
                evidence_summary=f"User account {target} created (EventID 4720)",
            ))
        return out


class PasswordReset(Rule):
    code = "P4"
    name = "Password Reset"
    default_severity = "Medium"
    category = "Account Management"
    logic_type = "single_event"
    windows_only = True
    recommended_action = "Confirm the password reset was requested by the user/helpdesk."

    def evaluate(self, events: List, cfg: RuleConfig, tenant_id: str) -> List[Alert]:
        out: List[Alert] = []
        for e in events:
            if win(e) not in (4723, 4724):
                continue
            target = getattr(e, "target_user", None) or getattr(e, "user", None) or "unknown"
            out.append(build_alert(
                self, cfg, tenant_id=tenant_id, primary_type="user", primary_value=target,
                evidence_events=[e], affected_user=target, affected_host=host(e),
                summary=f"Password reset for {target}",
                evidence_summary=f"Password reset for {target} (EventID {win(e)})",
            ))
        return out


RULES = [PrivilegeEscalation(), NewAdminAccount(), AccountCreated(), PasswordReset()]
