# Detection & Correlation Engine

The production detection engine, alert model, and correlation engine. Code in
`services/detection/`. Operates on normalized `CanonicalEvent`s — decoupled from
ClickHouse so it's fast and unit-testable. Every alert is evidence-based and
explainable: you can always see which events fired a rule and why.

## Layout
```
services/detection/
  signals.py        source-aware semantic predicates (is_failed_logon, ...)
  timeutil.py       event-time parsing, windowing, off-hours
  models.py         RuleConfig, Evidence, Alert (alert.schema.v2 shape)
  rule_base.py      Rule base + build_alert() + group_max_window()
  rules/
    authentication.py  A1 brute force, A2 off-hours, A3 impossible travel,
                       A4 pass-the-hash, A5 lockout, R1 recon spray
    privilege.py       P1 priv-esc, P2 new admin, P3 account created, P4 pwd reset
    lateral.py         L1 lateral movement, L2 SMB logon spike
    tamper.py          X1 scheduled task, X2 service installed, X3 audit cleared
  registry.py       rule catalog
  config.py         default_configs() + resolve(overrides)
  engine.py         DetectionEngine.run(events, tenant) -> grouped alerts
  grouping.py       merge firings of the same rule+entity into one alert
  evidence.py       build_alert_detail() — the drill-down bundle
  projection.py     compact event summary (shared with correlation)
  correlation/
    pivot_engine.py correlate(anchor, events, pivots, window) -> v1 response
  seed_scenarios.py synthetic events that trigger each rule
  demo.py           `python -m services.detection.demo`
```

## Part A — ported rules (A1–R1)
All 15 rules from the current tool's `runDetection()`, preserved with the same
thresholds/windows (see `default_config()` per rule and the PostgreSQL
`rule_definitions` seed). Confidence folds in the parser confidence of the
supporting events, so detections built on best-effort (e.g. loose syslog)
evidence score lower.

## Part B — source-awareness
Rules express intent through **signals** (`signals.py`), which know each source's
encoding:
- `is_failed_logon` = Windows 4625 **or** SSH "Failed password" (syslog) **or** a
  webhook auth-fail alert. So **A1 brute force and R1 recon spray work across
  sources** (verified: pure-syslog brute force fires A1 with `source_types:["syslog"]`).
- Windows-only rules (A4 pass-the-hash, A5 lockout, P1–P4, L1–L2, X1–X3) key off
  numeric `windows_event_id` and simply ignore non-Windows events.
- The engine also skips events below a configurable `min_parser_confidence`.

## Part C — alert model
`Alert.to_dict()` emits exactly `contracts/schemas/alert.schema.v2.json`
(validated in tests) — `alert_id` (deterministic: tenant+rule+primary entity, so
re-runs upsert), `rule_code/rule_name`, `severity`, `confidence`, `status`,
`first_seen`/`last_seen`, `primary_entity_type`/`value`, `affected_user/host`,
`src_ip`/`dst_ip`, `summary`, `evidence_summary`, `recommended_action`,
`matching_event_ids`, `evidence_count`, `entity_keys`, `correlation_keys`,
`tags`, `disposition` — plus deprecated aliases (`id`, `affected_ip`,
`event_count`). Workflow fields (`disposition`, `assigned_to`, notes) are merged
from Postgres by python-api, never stored in ClickHouse.

## Part D — correlation model
`correlate(anchor, events, pivots, window_minutes, alerts=)` →
`correlation-response.schema.v1.json`. Pivots: **user, ip, host, eventid**
(the current tool's exact set) plus **dst_ip, source** (this phase's additive
extension). One linear pass over the window, equality on the anchor's pivot
values — practical and fast, no query language. Each matched event carries
`matched_pivots`, a human `relationship_reason` ("same ip: 203.0.113.44"), and a
confidence-ready `relationship_strength`.

## Part E — investigation UX support
The outputs map straight onto the current tool's views:
- **alert → evidence list**: `evidence.build_alert_detail()` returns the alert +
  ordered evidence (anchor/supporting + offset). → `GET /api/v1/alerts/{id}`.
- **anchor event → related timeline**: `matched_events` sorted by time, with
  `time_offset_seconds` (the current tool's ±column).
- **same user / host / ip pivots**: `pivot_matches` + `related_users/hosts/ips`.
- **grouped story of an incident**: `grouped_stats` (event types, hosts, ips,
  users, alerted_count, **source_types** — how many sources the incident spans).
- **related detections**: `linked_alerts` (detections whose evidence intersects
  the correlated events).

## API contracts (deliverable 6)
See `contracts/openapi/internal-api.yaml`:
- `GET /api/v1/alerts?severity&rule` — Alerts list (alert v2 objects).
- `GET /api/v1/alerts/{id}` — `{ alert (v2), evidence[], evidence_count }`.
- `POST /api/v1/correlation` `{event_id, pivots[], window_minutes, timeline_bucket_minutes?}`
  → correlation-response v1.

## Configuration
`config.default_configs()` gives the ported defaults; `config.resolve(overrides)`
overlays per-tenant settings (the Settings view / `rule_configurations` table):
`{"A1": {"threshold": 8, "window_minutes": 5}, "A2": {"enabled": false}}`.

### Schema-driven settings (current)
Detection settings are **schema-driven** so new tunables need no bespoke UI or
migration:

- Fixed settings (`enabled`, `threshold`, `window_minutes`, `severity_override`)
  map to dedicated `rule_configurations` columns.
- Everything else is described once in `services/python-api/app/services/settings.py`:
  - `SETTINGS_SCHEMA` — **global** fields shown as table columns (today: `min_confidence`).
  - `RULE_PARAM_SCHEMA` — **per-rule** fields shown only in that rule's popup.
- Extra values persist in `rule_configurations.params` (JSONB) and reach the engine
  through `RuleConfig.extra`. `save_rules` validates/coerces by field `type`
  (`bool|int|float|enum`) and **merges** so a bulk save never wipes rule-specific values.
- The worker (`_load_configs`) loads `params` into `RuleConfig.extra` and applies them.

**Wired examples the engine consumes today:**
- `min_confidence` (all rules) — the worker drops detections below the floor
  (`worker.apply_min_confidence`).
- **A2 Off-Hours Logon** — `off_hours_start`, `off_hours_end`, `tz_offset` (the
  off-hours window; editable in the per-rule popup).
- **P1 Privilege Escalation** — `window_seconds` (a 4672 is flagged only if a 4624
  by the same user occurred within this window).

Adding a new setting = one entry in `SETTINGS_SCHEMA` (global) or `RULE_PARAM_SCHEMA["<code>"]`
(per-rule); the per-rule popup renders it automatically. Changes are audited
(`rule.settings.update`) and applied by the worker on its next cycle.

**API/UI:** `GET /api/v1/settings/rules` returns `schema` + per-rule `param_schema`;
`PUT /api/v1/settings/rules` accepts `params`. The Settings page has a per-row
**⚙ Edit** popup (php `POST /settings/rule`) for the full per-rule form incl.
rule-specific fields; the table's "Save all" edits the common columns for every rule.

## Try it
```bash
PYTHONPATH=. python -m services.detection.demo
```
Prints a detection for every seeded scenario and one correlation. Tests:
`pytest tests/python/test_detection_engine.py test_correlation_engine.py test_alert_model.py`.
