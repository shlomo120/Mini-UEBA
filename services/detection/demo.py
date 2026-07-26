"""Runnable demo: run the engine over the seeded scenarios and print the
resulting detections + one correlation. No database required.

    python -m services.detection.demo        (from repo root, PYTHONPATH=.)
"""
from __future__ import annotations

import json

from .correlation import correlate
from .engine import DetectionEngine
from .seed_scenarios import TENANT, all_events, scenarios


def main() -> None:
    eng = DetectionEngine()

    print("=== Detections per seeded scenario ===")
    for name, sc in scenarios().items():
        alerts = eng.run(sc["events"], TENANT)
        for a in alerts:
            print(f"  [{a.severity:8s}] {a.rule_code} {a.rule_name:24s} "
                  f"| {a.primary_entity_type}:{a.primary_entity_value} "
                  f"| conf={a.confidence:.2f} | {a.evidence_summary}")

    print("\n=== Correlation (anchor = last brute-force failed logon, pivots user+ip) ===")
    events = all_events()
    alerts = eng.run(events, TENANT)
    anchor = scenarios()["brute_force"]["events"][-1]
    resp = correlate(anchor, events, ["user", "ip"], window_minutes=60, alerts=alerts)
    print(f"  matched={resp['matched_count']}  stats={json.dumps(resp['grouped_stats'])}")
    print(f"  pivot_matches={json.dumps(resp['pivot_matches'])}")
    print(f"  linked_alerts={[la['rule_code'] for la in resp['linked_alerts']]}")
    print(f"  related_ips={resp['related_ips']}  source_types spanned={resp['grouped_stats']['source_types']}")


if __name__ == "__main__":
    main()
