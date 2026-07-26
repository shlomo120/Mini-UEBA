"""Quick message drafting (Phase 7).

Generates a concise, editable operational message for one event or a selected
SET of events — as an email draft and a WhatsApp-style draft. For a set it is
correlation-aware: it finds the common thread (dominant host/user/src_ip), the
severity/priority, the time span, and suggests a next action. Draft/copy only —
NO outbound sending integration. Scope-applied (a restricted user only drafts
from events they can see).
"""
from __future__ import annotations

from collections import Counter
from typing import Dict, List, Optional

from ..db import ch_query
from .scoping import event_filter, load_effective_scopes

_SEV_RANK = {"critical": 4, "high": 3, "medium": 2, "low": 1, "info": 0}


def _fetch(tenant_id: str, ids: List[str], user_id, role) -> List[Dict]:
    if not ids:
        return []
    scopes = load_effective_scopes(user_id, role)
    ssql, sparams = event_filter(scopes)
    params = {"t": tenant_id, "ids": ids[:500]}
    params.update(sparams)
    return ch_query(
        "SELECT event_uid, toString(event_time) AS event_time, severity, category, title, "
        "host, user, src_ip, source_type FROM ueba.normalized_events "
        "WHERE tenant_id = {t:String} AND event_uid IN {ids:Array(String)}"
        f"{ssql} ORDER BY event_time DESC",
        params,
    )


def _top(rows, key):
    c = Counter(r.get(key) for r in rows if r.get(key))
    return c.most_common(1)[0] if c else (None, 0)


def _priority(rows) -> str:
    m = max((_SEV_RANK.get(str(r.get("severity", "")).lower(), 0) for r in rows), default=0)
    return {4: "Critical", 3: "High", 2: "Medium", 1: "Low", 0: "Info"}[m]


def _next_action(priority: str, category: Optional[str]) -> str:
    cat = (category or "").lower()
    if "auth" in cat or "logon" in cat or "account" in cat:
        return "Review authentication activity for the affected account and consider forcing a password reset."
    if priority in ("Critical", "High"):
        return "Investigate the affected host/user now and isolate if confirmed malicious."
    return "Review the affected host/user activity and confirm whether this is expected."


def _summary(rows: List[Dict]) -> Dict:
    n = len(rows)
    host, host_n = _top(rows, "host")
    user, user_n = _top(rows, "user")
    ip, ip_n = _top(rows, "src_ip")
    src, _ = _top(rows, "source_type")
    cat, _ = _top(rows, "category")
    priority = _priority(rows)
    times = sorted(r.get("event_time") for r in rows if r.get("event_time"))
    span = (times[0], times[-1]) if times else (None, None)
    # "common thread": the dominant entity across the set
    thread = []
    if host and host_n > 1:
        thread.append(f"host {host} ({host_n}/{n})")
    if user and user_n > 1:
        thread.append(f"user {user} ({user_n}/{n})")
    if ip and ip_n > 1:
        thread.append(f"source IP {ip} ({ip_n}/{n})")
    return {"n": n, "host": host, "user": user, "ip": ip, "src": src, "category": cat,
            "priority": priority, "span": span, "thread": thread,
            "action": _next_action(priority, cat)}


def draft(tenant_id: str, ids: List[str], user_id, role) -> Dict:
    """Return {ok, email, whatsapp, count}. Empty (out-of-scope/none) is honest."""
    rows = _fetch(tenant_id, ids, user_id, role)
    if not rows:
        return {"ok": False, "count": 0, "email": "", "whatsapp": "",
                "error": "no visible events for the selection"}
    s = _summary(rows)
    single = s["n"] == 1
    r0 = rows[0]
    affected = " · ".join(x for x in [
        (f"host {s['host']}" if s["host"] else None),
        (f"user {s['user']}" if s["user"] else None),
        (f"src {s['ip']}" if s["ip"] else None),
    ] if x) or "n/a"
    thread = ("; ".join(s["thread"])) if s["thread"] else "no single dominant entity"
    when = (f"{s['span'][0]}" if single else f"{s['span'][0]} → {s['span'][1]}")

    if single:
        what = f"{r0.get('title') or r0.get('category') or 'Event'} ({r0.get('source_type')})"
    else:
        what = f"{s['n']} related events ({s['category'] or 'mixed'}, via {s['src'] or 'mixed sources'})"

    email = (
        f"Subject: [UEBA] {s['priority']} — {what}\n\n"
        f"Priority: {s['priority']}\n"
        f"What happened: {what}\n"
        f"Affected: {affected}\n"
        + ("" if single else f"Common thread: {thread}\n")
        + f"When: {when}\n"
        f"Suggested next action: {s['action']}\n\n"
        f"— Generated from Mini UEBA ({s['n']} event{'s' if s['n'] > 1 else ''})"
    )
    whatsapp = (
        f"*UEBA {s['priority']}* — {what}\n"
        f"Affected: {affected}\n"
        + ("" if single else f"Thread: {thread}\n")
        + f"When: {when}\n"
        f"Next: {s['action']}"
    )
    return {"ok": True, "count": s["n"], "priority": s["priority"],
            "email": email, "whatsapp": whatsapp}
