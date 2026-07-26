"""Identity and deduplication helpers.

- event_uid: unique row identity (never reused, so re-importing a file always
  produces distinct rows — we never silently merge across imports).
- dedup_hash: a *content* fingerprint. Used only to drop exact duplicates
  WITHIN a single batch (e.g. the same syslog line delivered twice in one flush),
  and available to a future offline dedup pass. It is deliberately NOT used to
  suppress cross-import rows, because "the same event happened again" is itself
  investigative signal we must not hide.
"""
from __future__ import annotations

import hashlib
import uuid
from typing import Optional


def new_event_uid() -> str:
    return "evt_" + uuid.uuid4().hex


def new_raw_id() -> str:
    return "raw_" + uuid.uuid4().hex


def dedup_hash(
    tenant_id: str,
    source_type: str,
    event_time: str,
    event_id: Optional[str],
    host: Optional[str],
    user: Optional[str],
    message: Optional[str],
) -> str:
    basis = "|".join(
        [
            tenant_id or "",
            source_type or "",
            event_time or "",
            event_id or "",
            host or "",
            user or "",
            (message or "")[:200],
        ]
    )
    return hashlib.sha1(basis.encode("utf-8", "replace")).hexdigest()
