"""Lateral-movement family: L1 lateral movement, L2 SMB logon spike.
Windows-specific (rely on network logon type)."""
from __future__ import annotations

from typing import List

from ..models import Alert, RuleConfig
from ..rule_base import Rule, build_alert, group_max_window
from ..signals import actor, host, is_network_logon, source_ip


class LateralMovement(Rule):
    code = "L1"
    name = "Lateral Movement"
    default_severity = "High"
    category = "Lateral Movement"
    logic_type = "multi_host"
    windows_only = True
    base_confidence = 0.8
    recommended_action = "Investigate the account's network logons across hosts."

    def default_config(self) -> RuleConfig:
        return RuleConfig(threshold=3, window_minutes=15)

    def evaluate(self, events: List, cfg: RuleConfig, tenant_id: str) -> List[Alert]:
        net = [e for e in events if is_network_logon(e) and actor(e) and host(e)]
        grouped = group_max_window(net, actor, cfg.window_minutes or 15)
        out: List[Alert] = []
        for user, evs in grouped.items():
            hosts = sorted({host(e) for e in evs if host(e)})
            if len(hosts) < (cfg.threshold or 3):
                continue
            out.append(build_alert(
                self, cfg, tenant_id=tenant_id, primary_type="user", primary_value=user,
                evidence_events=evs, affected_user=user, src_ip=source_ip(evs[-1]),
                summary=f"Lateral movement by {user} across {len(hosts)} hosts",
                evidence_summary=(f"{user} made network (Type 3) logons to {len(hosts)} hosts "
                                  f"({', '.join(hosts[:5])}) within {cfg.window_minutes or 15} min"),
            ))
        return out


class SmbLogonSpike(Rule):
    code = "L2"
    name = "SMB Logon Spike"
    default_severity = "High"
    category = "Lateral Movement"
    logic_type = "threshold_window"
    windows_only = True
    recommended_action = "Investigate the source for automated share access / scanning."

    def default_config(self) -> RuleConfig:
        return RuleConfig(threshold=3, window_minutes=5)

    def evaluate(self, events: List, cfg: RuleConfig, tenant_id: str) -> List[Alert]:
        net = [e for e in events if is_network_logon(e) and source_ip(e)]
        grouped = group_max_window(net, source_ip, cfg.window_minutes or 5)
        out: List[Alert] = []
        for src, evs in grouped.items():
            if len(evs) < (cfg.threshold or 3):
                continue
            conf = min(0.97, 0.7 + 0.05 * (len(evs) - (cfg.threshold or 3)))
            out.append(build_alert(
                self, cfg, tenant_id=tenant_id, primary_type="ip", primary_value=src,
                evidence_events=evs, src_ip=src,
                summary=f"SMB/network logon spike from {src}",
                evidence_summary=(f"{len(evs)}x network (Type 3) logon from {src} "
                                  f"within {cfg.window_minutes or 5} min"),
                confidence=conf,
            ))
        return out


RULES = [LateralMovement(), SmbLogonSpike()]
