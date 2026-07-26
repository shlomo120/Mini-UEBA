# detection

The production detection & correlation engine. Operates on normalized
`CanonicalEvent`s (decoupled from ClickHouse — fast, unit-testable). Full
walkthrough in [`docs/detection-correlation.md`](../../docs/detection-correlation.md).

## What's here
- **15 ported rules** (A1–R1) from the current tool's `runDetection()`, grouped
  by family under `rules/`, made source-aware via `signals.py`.
- **Alert model** (`models.py`) emitting `alert.schema.v2.json`; evidence is
  first-class (anchor/supporting) so every alert is explainable.
- **Correlation engine** (`correlation/pivot_engine.py`) emitting
  `correlation-response.schema.v1.json`; pivots user/ip/host/eventid/dst_ip/source.
- **Grouping** (`grouping.py`) and **evidence bundling** (`evidence.py`) for the
  Alerts list and drill-down views.
- **Seeded scenarios** (`seed_scenarios.py`) + a runnable **demo**.

## Run the demo
```bash
PYTHONPATH=. python -m services.detection.demo
```

## Use it
```python
from services.detection.engine import DetectionEngine
from services.detection.correlation import correlate
from services.detection.config import resolve

engine = DetectionEngine(configs=resolve(tenant_overrides))   # overrides optional
alerts = engine.run(events, tenant_id)                        # -> grouped Alert objects
resp   = correlate(anchor_event, events, ["user", "ip"], 5, alerts=alerts)
```

## Extend
Add a `Rule` subclass to the right `rules/*.py` family module and append it to
that module's `RULES` list — the registry picks it up. Express source conditions
through `signals.py`, not `source_type` branches.

## Boundary
Pure engine. In production the detection worker feeds it events queried from
ClickHouse and writes the resulting alerts/evidence back (see architecture.md
§1, §6.4); python-api serves alert-detail and correlation to php-web.
