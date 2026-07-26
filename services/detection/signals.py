"""Source-aware semantic signals.

Rules express intent ("this is a failed logon") and these predicates know how
each source encodes that intent. This is how the engine stays source-aware
(Part B) without branching on source_type inside every rule — and it keeps rules
readable and explainable.

Windows is the primary, high-fidelity source (numeric EventIDs). Syslog/webhook
are supported for the auth-oriented rules where a clear cross-source signal
exists (SSH "Failed password", generic alert categories). Rules that are
inherently Windows (privilege, scheduled tasks, services, audit-log clearing)
declare windows_only and simply ignore other sources.
"""
from __future__ import annotations

from typing import Optional

# --- cross-source authentication signals ---

_FAIL_PHRASES = ("failed password", "authentication failure", "failed login",
                 "invalid user", "auth fail", "login failed")
_SUCCESS_PHRASES = ("accepted password", "session opened", "login success",
                    "authentication succeeded")


def _msg(ev) -> str:
    return (getattr(ev, "message", None) or "").lower()


def is_failed_logon(ev) -> bool:
    if getattr(ev, "windows_event_id", None) == 4625:
        return True
    if "logon-failure" in (getattr(ev, "tags", None) or []):
        return True
    if getattr(ev, "source_type", "") in ("syslog", "webhook"):
        m = _msg(ev)
        if any(p in m for p in _FAIL_PHRASES):
            return True
        cat = (getattr(ev, "category", None) or "").lower()
        if "auth" in cat and any(w in m for w in ("fail", "invalid", "denied")):
            return True
    return False


def is_successful_logon(ev) -> bool:
    if getattr(ev, "windows_event_id", None) == 4624:
        return True
    if getattr(ev, "source_type", "") in ("syslog", "webhook"):
        return any(p in _msg(ev) for p in _SUCCESS_PHRASES)
    return False


def actor(ev) -> Optional[str]:
    """The acting user, ignoring machine/system accounts for entity purposes."""
    u = getattr(ev, "user", None)
    if not u or u in ("SYSTEM", "-") or u.endswith("$") or u.endswith("(machine)"):
        return None
    return u


def source_ip(ev) -> Optional[str]:
    ip = getattr(ev, "src_ip", None)
    if not ip or ip in ("-", "::1", "127.0.0.1", "0.0.0.0"):
        return None
    return ip


def host(ev) -> Optional[str]:
    return getattr(ev, "host", None) or None


# --- Windows-specific predicates (numeric EventID) ---

def win(ev) -> Optional[int]:
    return getattr(ev, "windows_event_id", None)


def is_network_logon(ev) -> bool:
    return win(ev) == 4624 and str(getattr(ev, "logon_type", "")) == "3"


def is_ntlm_network_logon(ev) -> bool:
    return (win(ev) == 4624 and str(getattr(ev, "logon_type", "")) == "3"
            and (getattr(ev, "auth_package", "") or "").upper() == "NTLM")
