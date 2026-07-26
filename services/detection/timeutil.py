"""Time helpers shared by rules and correlation.

Normalized events carry `event_time` as an ISO8601 string; rules need real
datetimes for windowing. Kept tiny and dependency-free.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional


def parse_dt(iso: Optional[str]) -> Optional[datetime]:
    if not iso:
        return None
    try:
        s = iso.replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def event_dt(ev) -> Optional[datetime]:
    return parse_dt(getattr(ev, "event_time", None))


def to_iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def sorted_by_time(events: List) -> List:
    return sorted(events, key=lambda e: event_dt(e) or datetime.min.replace(tzinfo=timezone.utc))


def is_off_hours(dt: datetime, tz_offset_hours: int, start_hour: int, end_hour: int) -> bool:
    """Off-hours = outside [end_hour, start_hour). Mirrors the current tool's
    default (before 08:00 or at/after 20:00), with start=20, end=8."""
    local_hour = (dt.hour + tz_offset_hours) % 24
    if start_hour > end_hour:            # e.g. 20..8 wraps midnight
        return local_hour >= start_hour or local_hour < end_hour
    return start_hour <= local_hour < end_hour
