"""Detection engine — runs enabled rules over a batch of normalized events and
returns grouped, evidence-based alerts.

Source-awareness (Part B): rules self-filter via signals (Windows rules key off
windows_event_id and simply ignore non-Windows events; cross-source rules use
semantic signals). The engine additionally skips events below a configurable
parser-confidence floor so best-effort parses don't fabricate detections.
"""
from __future__ import annotations

from typing import Dict, List, Optional

from .config import default_configs
from .grouping import group_alerts
from .models import Alert, RuleConfig
from .registry import REGISTRY, RuleRegistry


class DetectionEngine:
    def __init__(
        self,
        configs: Optional[Dict[str, RuleConfig]] = None,
        registry: RuleRegistry = REGISTRY,
        min_parser_confidence: float = 0.0,
    ) -> None:
        self.configs = configs or default_configs()
        self.registry = registry
        self.min_parser_confidence = min_parser_confidence

    def run(self, events: List, tenant_id: str) -> List[Alert]:
        usable = [
            e for e in events
            if (getattr(e, "parser_confidence", None) or 1.0) >= self.min_parser_confidence
        ]
        alerts: List[Alert] = []
        for rule in self.registry.all():
            cfg = self.configs.get(rule.code) or rule.default_config()
            if not cfg.enabled:
                continue
            alerts.extend(rule.evaluate(usable, cfg, tenant_id))
        return group_alerts(alerts)

    def run_as_dicts(self, events: List, tenant_id: str) -> List[Dict]:
        return [a.to_dict() for a in self.run(events, tenant_id)]
