"""Fine-grained visibility scoping (Phase 3) — enforcement helpers.

Semantics (see db/postgres/004_user_scopes.sql):
  - role 'admin'                 -> unrestricted (returns None).
  - non-admin with scope rows    -> allow-list: an event/alert is visible if it
    matches ANY scope row (union). "Syslog only", "only 10.0.0.0/8", etc.
  - non-admin with no scope rows -> unrestricted (backward compatible).

Builds ClickHouse WHERE fragments with server-side params (no interpolation).
"""
from __future__ import annotations

from collections import defaultdict
from typing import Dict, Optional, Tuple


def load_effective_scopes(user_id: Optional[str], role: str) -> Optional[Dict[str, list]]:
    if role == "admin" or not user_id:
        return None
    from ..db import pg_query  # lazy: keeps the pure filter builders import-safe for tests
    rows = pg_query(
        "SELECT scope_type, scope_value FROM user_scopes WHERE user_id = %s", (user_id,)
    )
    if not rows:
        return None  # no scopes => unrestricted (backward compatible)
    scopes: Dict[str, list] = defaultdict(list)
    for r in rows:
        scopes[r["scope_type"]].append(r["scope_value"])
    return dict(scopes)


def _build(scopes: Dict[str, list], *, source_col: str, host_col: str,
           ip_col: str, connector_col: Optional[str]) -> Tuple[str, Dict]:
    preds, params = [], {}
    n = 0

    def ph(val: str) -> str:
        nonlocal n
        k = f"scp{n}"
        n += 1
        params[k] = val
        return k

    for st in scopes.get("source_type", []):
        preds.append(f"{source_col} = {{{ph(st)}:String}}")
    for h in scopes.get("host", []):
        preds.append(f"{host_col} = {{{ph(h)}:String}}")
    for cidr in scopes.get("cidr", []):
        preds.append(f"({ip_col} != '' AND isIPAddressInRange({ip_col}, {{{ph(cidr)}:String}}))")
    if connector_col:
        for cn in scopes.get("connector", []):
            preds.append(f"{connector_col} = {{{ph(cn)}:String}}")
    if not preds:
        # scopes is non-empty here (callers return early on falsy scopes), but none
        # of the scope rows could be expressed against this table's columns. Fail
        # CLOSED — a restricted user must never fall through to unrestricted access.
        return " AND 0", {}
    return " AND (" + " OR ".join(preds) + ")", params


def event_filter(scopes: Optional[Dict[str, list]]) -> Tuple[str, Dict]:
    """WHERE fragment for ueba.normalized_events."""
    if not scopes:
        return "", {}
    return _build(scopes, source_col="source_type", host_col="host",
                  ip_col="src_ip", connector_col="connector_id")


def alert_filter(scopes: Optional[Dict[str, list]]) -> Tuple[str, Dict]:
    """WHERE fragment for ueba.detections (source_types is an Array; no connector col).

    Note: the detections table has no connector column, so a *connector*-only scope
    cannot be expressed here. Rather than leak all detections, such a scope falls
    through to the fail-closed branch below (match nothing). The event-level
    fallback in list_alerts uses event_filter, which DOES enforce connector scope.
    """
    if not scopes:
        return "", {}
    preds, params = [], {}
    i = 0
    for st in scopes.get("source_type", []):
        k = f"ascp{i}"; i += 1; params[k] = st
        preds.append(f"has(source_types, {{{k}:String}})")
    for h in scopes.get("host", []):
        k = f"ascp{i}"; i += 1; params[k] = h
        preds.append(f"affected_host = {{{k}:String}}")
    for cidr in scopes.get("cidr", []):
        k = f"ascp{i}"; i += 1; params[k] = cidr
        preds.append(f"(src_ip != '' AND isIPAddressInRange(src_ip, {{{k}:String}}))")
    if not preds:
        return " AND 0", {}  # fail CLOSED (see _build) — never unrestricted for a scoped user
    return " AND (" + " OR ".join(preds) + ")", params
