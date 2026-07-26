"""Authentication-family rules: A1 brute force, A2 off-hours logon,
A3 impossible travel, A4 pass-the-hash, A5 account lockout, R1 recon spray.

A1/A2/A3/R1 are source-aware (Windows + syslog/webhook via signals); A4/A5 are
Windows-specific (they depend on Windows logon-type / EventID semantics).
"""
from __future__ import annotations

from collections import defaultdict
from typing import List

from ..models import Alert, RuleConfig
from ..rule_base import Rule, build_alert, group_max_window
from ..signals import (
    actor, host, is_failed_logon, is_ntlm_network_logon, is_successful_logon,
    source_ip, win,
)
from ..timeutil import event_dt, is_off_hours, sorted_by_time


def _prim_ip_or_host(src, evs):
    return "ip" if any(source_ip(e) == src for e in evs) else "host"


class BruteForce(Rule):
    code = "A1"
    name = "Brute Force Detected"
    default_severity = "Critical"
    category = "Authentication"
    logic_type = "threshold_window"
    windows_only = False
    recommended_action = "Block source IP, investigate account. Review lockout policy."

    def default_config(self) -> RuleConfig:
        return RuleConfig(threshold=5, window_minutes=10)

    def evaluate(self, events: List, cfg: RuleConfig, tenant_id: str) -> List[Alert]:
        fails = [e for e in events if is_failed_logon(e)]
        grouped = group_max_window(fails, lambda e: source_ip(e) or host(e), cfg.window_minutes or 10)
        out: List[Alert] = []
        for src, evs in grouped.items():
            if len(evs) < (cfg.threshold or 5):
                continue
            users = sorted({actor(e) for e in evs if actor(e)})
            hosts = sorted({host(e) for e in evs if host(e)})
            ptype = _prim_ip_or_host(src, evs)
            conf = min(0.99, 0.7 + 0.03 * (len(evs) - (cfg.threshold or 5)))
            tgt = f" targeting {users[0]}" if len(users) == 1 else ""
            out.append(build_alert(
                self, cfg, tenant_id=tenant_id, primary_type=ptype, primary_value=src,
                evidence_events=evs,
                src_ip=src if ptype == "ip" else None,
                affected_host=(hosts[0] if len(hosts) == 1 else None) or (src if ptype == "host" else None),
                affected_user=users[0] if len(users) == 1 else None,
                summary=f"Brute force from {src}{tgt}",
                evidence_summary=f"{len(evs)}x failed logon from {src} within {cfg.window_minutes or 10} min",
                confidence=conf,
            ))
        return out


class OffHoursLogon(Rule):
    code = "A2"
    name = "Off-Hours Logon"
    default_severity = "Medium"
    category = "Authentication"
    logic_type = "single_event"
    windows_only = False
    base_confidence = 0.6
    recommended_action = "Verify with the user whether the logon was intentional."

    def default_config(self) -> RuleConfig:
        return RuleConfig(extra={"tz_offset": 0, "off_hours_start": 20, "off_hours_end": 8})

    def evaluate(self, events: List, cfg: RuleConfig, tenant_id: str) -> List[Alert]:
        tz = cfg.extra.get("tz_offset", 0)
        start = cfg.extra.get("off_hours_start", 20)
        end = cfg.extra.get("off_hours_end", 8)
        out: List[Alert] = []
        for e in events:
            if not is_successful_logon(e):
                continue
            u = actor(e)
            dt = event_dt(e)
            if not u or dt is None or not is_off_hours(dt, tz, start, end):
                continue
            out.append(build_alert(
                self, cfg, tenant_id=tenant_id, primary_type="user", primary_value=u,
                evidence_events=[e], affected_user=u, affected_host=host(e), src_ip=source_ip(e),
                summary=f"Off-hours logon by {u}",
                evidence_summary=f"Successful logon by {u} at {dt.strftime('%H:%M UTC')} (outside business hours)",
            ))
        return out


class ImpossibleTravel(Rule):
    code = "A3"
    name = "Impossible Travel"
    default_severity = "Critical"
    category = "Authentication"
    logic_type = "threshold_window"
    windows_only = False
    base_confidence = 0.85
    recommended_action = "Investigate both source IPs immediately. Possible account takeover."

    def default_config(self) -> RuleConfig:
        return RuleConfig(threshold=2, window_minutes=5)

    def evaluate(self, events: List, cfg: RuleConfig, tenant_id: str) -> List[Alert]:
        logons = [e for e in events if is_successful_logon(e) and actor(e) and source_ip(e)]
        by_user = defaultdict(list)
        for e in logons:
            by_user[actor(e)].append(e)
        wsec = (cfg.window_minutes or 5) * 60
        out: List[Alert] = []
        for u, evs in by_user.items():
            evs = sorted_by_time(evs)
            found = None
            for i in range(len(evs)):
                for j in range(i + 1, len(evs)):
                    dti, dtj = event_dt(evs[i]), event_dt(evs[j])
                    if dti is None or dtj is None or (dtj - dti).total_seconds() > wsec:
                        break
                    if source_ip(evs[i]) != source_ip(evs[j]):
                        found = (evs[i], evs[j])
                        break
                if found:
                    break
            if found:
                a, b = found
                out.append(build_alert(
                    self, cfg, tenant_id=tenant_id, primary_type="user", primary_value=u,
                    evidence_events=[a, b], anchor=b, affected_user=u,
                    src_ip=source_ip(b), affected_host=host(b),
                    summary=f"Impossible travel for {u}",
                    evidence_summary=(f"{u} logged in from {source_ip(a)} then {source_ip(b)} "
                                      f"within {cfg.window_minutes or 5} min"),
                ))
        return out


class PassTheHash(Rule):
    code = "A4"
    name = "Pass-the-Hash Indicator"
    default_severity = "Critical"
    category = "Authentication"
    logic_type = "single_event"
    windows_only = True
    recommended_action = "Isolate the host, rotate credentials, investigate lateral movement."

    def evaluate(self, events: List, cfg: RuleConfig, tenant_id: str) -> List[Alert]:
        out: List[Alert] = []
        for e in events:
            if not is_ntlm_network_logon(e):
                continue
            h = host(e) or "unknown-host"
            out.append(build_alert(
                self, cfg, tenant_id=tenant_id, primary_type="host", primary_value=h,
                evidence_events=[e], affected_host=host(e), affected_user=actor(e), src_ip=source_ip(e),
                summary=f"Pass-the-hash indicator on {h}",
                evidence_summary="Network logon (Type 3) using NTLM - pass-the-hash indicator",
            ))
        return out


class AccountLockout(Rule):
    code = "A5"
    name = "Account Lockout"
    default_severity = "High"
    category = "Account Management"
    logic_type = "single_event"
    windows_only = True
    recommended_action = "Check for brute force against the account; confirm with the user."

    def evaluate(self, events: List, cfg: RuleConfig, tenant_id: str) -> List[Alert]:
        out: List[Alert] = []
        for e in events:
            if win(e) != 4740:
                continue
            target = getattr(e, "target_user", None) or getattr(e, "user", None) or "unknown"
            out.append(build_alert(
                self, cfg, tenant_id=tenant_id, primary_type="user", primary_value=target,
                evidence_events=[e], affected_user=target, affected_host=host(e),
                summary=f"Account locked out: {target}",
                evidence_summary=f"Account {target} was locked out (EventID 4740)",
            ))
        return out


class ReconSpray(Rule):
    code = "R1"
    name = "Recon Spray"
    default_severity = "High"
    category = "Recon"
    logic_type = "threshold_window"
    windows_only = False
    base_confidence = 0.8
    recommended_action = "Investigate the source IP for password spraying / enumeration."

    def default_config(self) -> RuleConfig:
        return RuleConfig(threshold=10, window_minutes=30)

    def evaluate(self, events: List, cfg: RuleConfig, tenant_id: str) -> List[Alert]:
        fails = [e for e in events if is_failed_logon(e) and source_ip(e)]
        grouped = group_max_window(fails, source_ip, cfg.window_minutes or 30)
        out: List[Alert] = []
        for src, evs in grouped.items():
            users = {(getattr(e, "user", None) or getattr(e, "target_user", None)) for e in evs}
            users.discard(None)
            users.discard("SYSTEM")
            if len(users) < (cfg.threshold or 10):
                continue
            out.append(build_alert(
                self, cfg, tenant_id=tenant_id, primary_type="ip", primary_value=src,
                evidence_events=evs, src_ip=src,
                summary=f"Password spray from {src}",
                evidence_summary=(f"Failed logons for {len(users)} distinct users from {src} "
                                  f"within {cfg.window_minutes or 30} min"),
            ))
        return out


RULES = [BruteForce(), OffHoursLogon(), ImpossibleTravel(), PassTheHash(), AccountLockout(), ReconSpray()]
