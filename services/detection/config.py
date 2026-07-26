"""Rule configuration defaults + resolution.

default_configs() returns the per-rule defaults (mirroring the current tool's
getDefaultSettings() and the PostgreSQL rule_definitions seed). In production
these are overlaid with per-tenant rows from rule_configurations; resolve()
applies a dict of overrides on top of the defaults.
"""
from __future__ import annotations

from dataclasses import replace
from typing import Dict, Optional

from .models import RuleConfig
from .registry import REGISTRY


def default_configs() -> Dict[str, RuleConfig]:
    return {rule.code: rule.default_config() for rule in REGISTRY.all()}


def resolve(overrides: Optional[Dict[str, dict]] = None) -> Dict[str, RuleConfig]:
    """Merge per-tenant overrides (code -> partial settings) onto the defaults.
    Unknown keys are ignored; missing rules keep their default config."""
    configs = default_configs()
    for code, ov in (overrides or {}).items():
        if code not in configs:
            continue
        base = configs[code]
        configs[code] = replace(
            base,
            enabled=ov.get("enabled", base.enabled),
            threshold=ov.get("threshold", base.threshold),
            window_minutes=ov.get("window_minutes", base.window_minutes),
            severity_override=ov.get("severity_override", base.severity_override),
            extra={**base.extra, **(ov.get("extra") or {})},
        )
    return configs
