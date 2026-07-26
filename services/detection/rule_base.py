"""Rule base class + shared alert-construction and windowing helpers.

Centralizing alert assembly here (evidence roles, entity/correlation-key union,
confidence, first/last_seen) keeps each rule short and focused on its detection
logic — the opposite of parser/rule spaghetti. Confidence folds in parser
confidence of the supporting events, so a detection built from low-confidence
(e.g. best-effort syslog) evidence is scored lower (Part B).
"""
from __future__ import annotations

from collections import defaultdict
from typing import Callable, Dict, List, Optional

from .models import Alert, Evidence, RuleConfig
from .timeutil import event_dt, sorted_by_time, to_iso


class Rule:
    code: str = ""
    name: str = ""
    default_severity: str = "Medium"
    category: str = ""
    logic_type: str = "single_event"
    windows_only: bool = True
    recommended_action: str = ""
    base_confidence: float = 0.9

    def default_config(self) -> RuleConfig:
        return RuleConfig()

    def evaluate(self, events: List, cfg: RuleConfig, tenant_id: str) -> List[Alert]:
        raise NotImplementedError


# --- windowing ---------------------------------------------------------------

def group_max_window(events: List, key_fn: Callable, window_minutes: int) -> Dict[str, List]:
    """Group by key and, within each key, return the densest run of events that
    fit inside `window_minutes`. Faithful port of the current tool's groupBy()
    sliding window. window_minutes=0 groups only exact-time coincidences."""
    buckets: Dict[str, List] = defaultdict(list)
    for e in events:
        k = key_fn(e)
        if k:
            buckets[k].append(e)
    wsec = window_minutes * 60
    result: Dict[str, List] = {}
    for k, arr in buckets.items():
        arr = sorted_by_time(arr)
        best: List = []
        for i in range(len(arr)):
            ti = event_dt(arr[i])
            if ti is None:
                continue
            window = [arr[i]]
            for j in range(i + 1, len(arr)):
                tj = event_dt(arr[j])
                if tj is not None and (tj - ti).total_seconds() <= wsec:
                    window.append(arr[j])
                else:
                    break
            if len(window) > len(best):
                best = window
        if best:
            result[k] = best
    return result


# --- alert assembly ----------------------------------------------------------

def _parser_conf(ev) -> float:
    v = getattr(ev, "parser_confidence", None)
    return v if isinstance(v, (int, float)) else 1.0


def build_alert(
    rule: "Rule",
    cfg: RuleConfig,
    *,
    tenant_id: str,
    primary_type: str,
    primary_value: str,
    evidence_events: List,
    summary: str,
    evidence_summary: str,
    affected_user: Optional[str] = None,
    affected_host: Optional[str] = None,
    src_ip: Optional[str] = None,
    dst_ip: Optional[str] = None,
    anchor=None,
    extra_tags: tuple = (),
    confidence: Optional[float] = None,
) -> Alert:
    evs = sorted_by_time(evidence_events)
    if anchor is None and evs:
        anchor = evs[-1]                        # the triggering (latest) event
    times = [event_dt(e) for e in evs if event_dt(e)]
    first_seen = to_iso(min(times)) if times else ""
    last_seen = to_iso(max(times)) if times else ""

    evidence: List[Evidence] = []
    entity_keys: set = set()
    corr_keys: set = set()
    source_types: List[str] = []
    for e in evs:
        entity_keys.update(getattr(e, "entity_keys", []) or [])
        corr_keys.update(getattr(e, "correlation_keys", []) or [])
        st = getattr(e, "source_type", "") or ""
        if st:
            source_types.append(st)
        evidence.append(Evidence(
            event_uid=getattr(e, "event_uid", ""),
            event_time=to_iso(event_dt(e)) if event_dt(e) else "",
            role="anchor" if e is anchor else "supporting",
            event_id=str(getattr(e, "event_id", "") or ""),
            title=getattr(e, "title", "") or "",
            source_type=st,
        ))

    conf = (confidence if confidence is not None else rule.base_confidence)
    conf *= min((_parser_conf(e) for e in evs), default=1.0)

    return Alert(
        tenant_id=tenant_id,
        rule_code=rule.code,
        rule_name=rule.name,
        severity=cfg.severity_override or rule.default_severity,
        confidence=conf,
        first_seen=first_seen,
        last_seen=last_seen,
        primary_entity_type=primary_type,
        primary_entity_value=primary_value,
        summary=summary,
        evidence_summary=evidence_summary,
        recommended_action=rule.recommended_action,
        evidence=evidence,
        source_types=sorted(set(source_types)),
        affected_user=affected_user,
        affected_host=affected_host,
        src_ip=src_ip,
        dst_ip=dst_ip,
        entity_keys=sorted(entity_keys),
        correlation_keys=sorted(corr_keys),
        tags=[rule.category.lower().replace(" ", "_"), *extra_tags] if rule.category else list(extra_tags),
    )
