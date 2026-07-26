"""Connector health classification.

Turns raw counters into the one thing an admin needs at a glance: is this source
healthy, noisy, or broken? Deliberately simple and explainable — no ML, just
last-seen + error-rate + volume thresholds.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Dict, Optional

# Tunable thresholds (could move to per-connector config later).
DOWN_AFTER_MIN = 60          # live source silent this long -> down
DEGRADED_ERROR_RATIO = 0.2   # >20% parse failures -> degraded
NOISY_PER_HOUR = 5000        # healthy but very loud -> flag as noisy


def compute_status(
    last_event_at: Optional[datetime],
    events_last_hour: int,
    error_count_last_hour: int,
    is_live: bool,
    now: Optional[datetime] = None,
) -> Dict:
    now = now or datetime.now(timezone.utc)
    if last_event_at is None:
        return {"status": "unknown", "reason": "no events received yet", "noisy": False}

    total = events_last_hour + error_count_last_hour
    error_ratio = (error_count_last_hour / total) if total else 0.0
    noisy = events_last_hour >= NOISY_PER_HOUR

    # A live source that has gone silent is down; file/webhook sources are
    # request-driven, so silence is normal (they stay healthy).
    if is_live and last_event_at < now - timedelta(minutes=DOWN_AFTER_MIN):
        return {"status": "down", "reason": f"no events for >{DOWN_AFTER_MIN}m", "noisy": noisy}
    if error_ratio >= DEGRADED_ERROR_RATIO:
        return {"status": "degraded", "reason": f"{int(error_ratio*100)}% parse failures", "noisy": noisy}
    if noisy:
        return {"status": "noisy", "reason": f"{events_last_hour}/h events", "noisy": True}
    return {"status": "healthy", "reason": "ok", "noisy": False}


LIVE_SOURCE_TYPES = {"syslog", "snmp", "windows_wec"}


def is_live(source_type: str) -> bool:
    return source_type in LIVE_SOURCE_TYPES
