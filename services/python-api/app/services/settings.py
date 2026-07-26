"""Detection rule settings (Phase 6) — read merged config + write per-tenant
overrides to rule_configurations. The detection worker loads these overrides and
runs with them, so saved settings actually take effect. Changes are audited.
"""
from __future__ import annotations

import json
from typing import Dict, List, Optional

from ..db import pg_exec, pg_query

# ---------------------------------------------------------------------------- #
# Schema-driven extensible detection settings (Phase 3).
#
# The FIXED settings (enabled/threshold/window/severity) map to dedicated columns.
# Any OTHER tunable is described HERE, in one place, and stored in the JSONB
# `params` column — so adding a new setting is a one-line schema addition (no new
# column, no bespoke UI). The UI renders a control per schema entry; save_rules
# validates by `type`; the worker reads params via RuleConfig.extra.
#
# type: 'float' | 'int' | 'bool' | 'enum'  (enum needs "options")
# ---------------------------------------------------------------------------- #
SETTINGS_SCHEMA: List[Dict] = [
    {"key": "min_confidence", "type": "float", "label": "Min confidence",
     "default": 0.0, "min": 0.0, "max": 1.0, "step": 0.05,
     "help": "Drop detections from this rule below this confidence (0 = keep all)."},
    # To add a new setting, append one entry here — nothing else in the UI changes.
    # e.g. {"key":"cooldown_minutes","type":"int","label":"Cooldown (min)","default":0,"min":0,
    #       "help":"Suppress repeat detections within this window."}
]


# Per-rule extra settings (rendered in the per-rule popup only). The A2 rule
# already consumes these from RuleConfig.extra (off-hours window + tz offset).
RULE_PARAM_SCHEMA: Dict[str, List[Dict]] = {
    "A2": [
        {"key": "off_hours_start", "type": "int", "label": "Off-hours start (hour)",
         "default": 20, "min": 0, "max": 23,
         "help": "Local hour when off-hours begins (0–23). e.g. 20 = 8pm."},
        {"key": "off_hours_end", "type": "int", "label": "Off-hours end (hour)",
         "default": 8, "min": 0, "max": 23,
         "help": "Local hour when off-hours ends (0–23). e.g. 8 = 8am."},
        {"key": "tz_offset", "type": "int", "label": "Timezone offset (hours)",
         "default": 0, "min": -12, "max": 14,
         "help": "Offset applied to event timestamps before the off-hours check."},
    ],
    "P1": [
        {"key": "window_seconds", "type": "int", "label": "Escalation window (sec)",
         "default": 30, "min": 1, "max": 3600,
         "help": "Flag a privilege assignment (4672) only if a logon (4624) by the same "
                 "user occurred within this many seconds before it."},
    ],
}


def settings_schema() -> List[Dict]:
    """Global settings shown as columns in the table (apply to every rule)."""
    return SETTINGS_SCHEMA


def schema_for(rule_code: str) -> List[Dict]:
    """All editable extra fields for one rule: global + rule-specific."""
    return SETTINGS_SCHEMA + RULE_PARAM_SCHEMA.get(rule_code, [])


def _coerce(field: Dict, raw):
    """Validate/coerce one param value by its schema type; None -> use default."""
    t = field["type"]
    d = field.get("default")
    if raw is None or raw == "":
        return d
    try:
        if t == "bool":
            return bool(raw) and str(raw) not in ("0", "false", "False")
        if t == "int":
            v = int(raw)
        elif t == "float":
            v = float(raw)
        elif t == "enum":
            return raw if raw in field.get("options", []) else d
        else:
            return d
    except (TypeError, ValueError):
        return d
    if "min" in field:
        v = max(field["min"], v)
    if "max" in field:
        v = min(field["max"], v)
    return v


def get_rules(tenant_id: str) -> List[Dict]:
    from services.detection.config import default_configs
    from services.detection.registry import REGISTRY
    defaults = default_configs()
    rows = pg_query(
        "SELECT rd.rule_code, rc.enabled, rc.threshold, rc.window_minutes, rc.severity_override, rc.params "
        "FROM rule_configurations rc JOIN rule_definitions rd ON rd.id = rc.rule_definition_id "
        "WHERE rc.tenant_id = %s", (tenant_id,))
    ov = {r["rule_code"]: r for r in rows}
    out = []
    for code, cfg in defaults.items():
        rule = REGISTRY.get(code)
        o = ov.get(code)
        stored = {}
        if o and o.get("params"):
            stored = o["params"] if isinstance(o["params"], dict) else json.loads(o["params"] or "{}")
        fields = schema_for(code)
        # Effective value per field: stored override -> rule's own default (cfg.extra)
        # -> schema default. So the popup shows the true current value (e.g. A2's 20/8).
        params = {}
        for f in fields:
            k = f["key"]
            if k in stored:
                params[k] = stored[k]
            elif k in (cfg.extra or {}):
                params[k] = cfg.extra[k]
            else:
                params[k] = f.get("default")
        out.append({
            "rule_code": code, "rule_name": rule.name, "category": rule.category,
            "severity": (o and o["severity_override"]) or rule.default_severity,
            "enabled": o["enabled"] if o else cfg.enabled,
            "threshold": (o["threshold"] if o and o["threshold"] is not None else cfg.threshold),
            "window_minutes": (o["window_minutes"] if o and o["window_minutes"] is not None else cfg.window_minutes),
            "params": params,
            "param_schema": fields,   # global + rule-specific — drives the per-rule popup
            "overridden": bool(o),
        })
    return out


def save_rules(tenant_id: str, updates: List[Dict], user_id: Optional[str] = None) -> Dict:
    """Upsert per-tenant rule overrides. Validates threshold>0 and window>=0
    (invalid values are dropped, not stored). Returns counts."""
    from services.detection.registry import REGISTRY
    saved, skipped = 0, 0
    for u in updates:
        code = u.get("rule_code")
        if code not in REGISTRY._by_code:  # noqa: SLF001 — internal map, read-only
            skipped += 1
            continue
        rd = pg_query("SELECT id FROM rule_definitions WHERE rule_code = %s AND tenant_id IS NULL", (code,))
        if not rd:
            skipped += 1
            continue
        threshold = _pos_int(u.get("threshold"))
        window = _nonneg_int(u.get("window_minutes"))
        # Schema-driven extra params (global + rule-specific). Merge PRESENT values
        # onto the existing stored params, so a bulk table-save that only sends the
        # global fields doesn't wipe rule-specific ones (e.g. A2's off-hours).
        existing = pg_query("SELECT params FROM rule_configurations WHERE tenant_id=%s AND rule_definition_id=%s",
                            (tenant_id, rd[0]["id"]))
        prev = {}
        if existing and existing[0].get("params"):
            prev = existing[0]["params"] if isinstance(existing[0]["params"], dict) else json.loads(existing[0]["params"] or "{}")
        in_params = u.get("params") or {}
        params = dict(prev)
        for f in schema_for(code):
            k = f["key"]
            if k in in_params and in_params[k] is not None and in_params[k] != "":
                params[k] = _coerce(f, in_params[k])
        # updated_by is a FK to users(id); the dev-bootstrap admin isn't a DB row,
        # so resolve via a scalar subquery that yields NULL when the user is absent.
        pg_exec(
            """
            INSERT INTO rule_configurations
                (tenant_id, rule_definition_id, enabled, threshold, window_minutes, params, updated_by, updated_at)
            VALUES (%s,%s,%s,%s,%s,%s,(SELECT id FROM users WHERE id = %s), now())
            ON CONFLICT (tenant_id, rule_definition_id) DO UPDATE
              SET enabled = EXCLUDED.enabled, threshold = EXCLUDED.threshold,
                  window_minutes = EXCLUDED.window_minutes, params = EXCLUDED.params,
                  updated_by = EXCLUDED.updated_by, updated_at = now()
            """,
            (tenant_id, rd[0]["id"], bool(u.get("enabled", True)), threshold, window,
             json.dumps(params), user_id),
        )
        saved += 1
    _audit(tenant_id, user_id, "rule.settings.update", {"saved": saved, "skipped": skipped})
    return {"saved": saved, "skipped": skipped}


def _pos_int(v) -> Optional[int]:
    try:
        n = int(v)
        return n if n > 0 else None
    except (TypeError, ValueError):
        return None


def _nonneg_int(v) -> Optional[int]:
    try:
        n = int(v)
        return n if n >= 0 else None
    except (TypeError, ValueError):
        return None


def _audit(tenant_id: str, user_id: Optional[str], action: str, detail: Dict) -> None:
    import json
    try:
        pg_exec(
            "INSERT INTO audit_log (tenant_id, actor_user_id, action, target_type, detail) "
            "VALUES (%s,%s,%s,'rule',%s)",
            (tenant_id, user_id, action, json.dumps(detail)),
        )
    except Exception:  # noqa: BLE001 — auditing must never block the operation
        pass
