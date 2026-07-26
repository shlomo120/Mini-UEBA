"""Real authentication (Phase 2).

Passwords hashed with PBKDF2-HMAC-SHA256 (stdlib — no extra dependency), stored
as `pbkdf2_sha256$<iters>$<salt_hex>$<hash_hex>` in users.password_hash. php-web
calls authenticate() via python-api (it has no DB driver); the BFF boundary is
preserved. Users with a disabled hash ('!disabled') or status != 'active' cannot
log in.
"""
from __future__ import annotations

import hashlib
import hmac
import os
from typing import Dict, Optional

from ..db import pg_exec, pg_query

_ITERATIONS = 120_000
_SCHEME = "pbkdf2_sha256"

# Failed-login protection (Phase 5). Sliding window keyed by lowercased email.
_MAX_FAILS = int(os.environ.get("LOGIN_MAX_FAILS", "5"))
_WINDOW_MIN = int(os.environ.get("LOGIN_WINDOW_MINUTES", "15"))
_LOCKOUT_MIN = int(os.environ.get("LOGIN_LOCKOUT_MINUTES", "15"))


def _ident(email: str) -> str:
    return (email or "").strip().lower()


def _lock_seconds(ident: str) -> int:
    """Seconds remaining on an active lockout for this identifier (0 if not locked)."""
    rows = pg_query(
        "SELECT GREATEST(0, EXTRACT(EPOCH FROM (locked_until - now())))::int AS secs "
        "FROM login_throttle WHERE identifier = %s AND locked_until IS NOT NULL AND locked_until > now()",
        (ident,))
    return int(rows[0]["secs"]) if rows else 0


def _register_failure(ident: str) -> bool:
    """Count a failed attempt in the sliding window; lock the identifier once the
    threshold is reached. Returns True if now locked. Never raises into auth."""
    try:
        rows = pg_query(
            f"""
            INSERT INTO login_throttle (identifier, fail_count, window_start, updated_at)
            VALUES (%s, 1, now(), now())
            ON CONFLICT (identifier) DO UPDATE SET
              fail_count = CASE WHEN login_throttle.window_start < now() - INTERVAL '{_WINDOW_MIN} minutes'
                                THEN 1 ELSE login_throttle.fail_count + 1 END,
              window_start = CASE WHEN login_throttle.window_start < now() - INTERVAL '{_WINDOW_MIN} minutes'
                                  THEN now() ELSE login_throttle.window_start END,
              updated_at = now()
            RETURNING fail_count
            """,
            (ident,))
        count = rows[0]["fail_count"] if rows else 1
        if count >= _MAX_FAILS:
            pg_exec(f"UPDATE login_throttle SET locked_until = now() + INTERVAL '{_LOCKOUT_MIN} minutes' "
                    "WHERE identifier = %s", (ident,))
            return True
    except Exception as exc:  # noqa: BLE001 — throttle must never block a real login flow
        import logging
        logging.getLogger("api.auth").warning("login throttle update failed: %s", exc)
    return False


def _reset_throttle(ident: str) -> None:
    try:
        pg_exec("DELETE FROM login_throttle WHERE identifier = %s", (ident,))
    except Exception:  # noqa: BLE001
        pass


def clear_lock(email: str) -> None:
    """Admin recovery: clear any lockout/counter for an email (used by unlock)."""
    _reset_throttle(_ident(email))


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _ITERATIONS)
    return f"{_SCHEME}${_ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: Optional[str]) -> bool:
    if not stored or not stored.startswith(_SCHEME + "$"):
        return False  # e.g. '!disabled' — no valid password set
    try:
        _scheme, iters, salt_hex, hash_hex = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), int(iters))
        return hmac.compare_digest(dk.hex(), hash_hex)
    except (ValueError, TypeError):
        return False


def _audit_login(tenant_id, user_id, action: str, email: str) -> None:
    """Record a login outcome (success/failed/disabled). Best-effort; never blocks
    auth. Failed/unknown-user attempts have no user_id/tenant — recorded as such."""
    import json
    import logging
    try:
        pg_exec(
            "INSERT INTO audit_log (tenant_id, actor_user_id, actor_email, action, target_type, detail) "
            "VALUES (%s, (SELECT id FROM users WHERE id = %s), %s, %s, 'auth', %s)",
            (tenant_id, user_id, email, action, json.dumps({})),
        )
    except Exception as exc:  # noqa: BLE001
        logging.getLogger("api.auth").warning("login audit write failed: %s", exc)


def authenticate(email: str, password: str) -> Optional[Dict]:
    """Return principal dict on success, {'error': 'locked', 'retry_after': secs}
    when the identifier is temporarily locked out, {'error': 'disabled'} if the
    account is disabled, or None on bad credentials / unknown user.

    Failed attempts (bad password, unknown user, disabled) count toward a
    sliding-window lockout keyed by the submitted email — so an attacker probing
    a non-existent address is throttled identically (no user enumeration). A
    successful login resets the counter."""
    ident = _ident(email)
    secs = _lock_seconds(ident)
    if secs > 0:
        _audit_login(None, None, "login.locked", email)
        return {"error": "locked", "retry_after": secs}
    rows = pg_query(
        "SELECT u.id, u.tenant_id, u.email, u.display_name, u.password_hash, u.status, "
        "r.name AS role FROM users u LEFT JOIN roles r ON r.id = u.role_id "
        "WHERE u.email = %s LIMIT 1",
        (email,),
    )
    if not rows:
        _register_failure(ident)
        _audit_login(None, None, "login.failed", email)
        return None
    u = rows[0]
    if u["status"] != "active":
        _register_failure(ident)
        _audit_login(str(u["tenant_id"]), str(u["id"]), "login.disabled", email)
        return {"error": "disabled"}
    if not verify_password(password, u["password_hash"]):
        _register_failure(ident)
        _audit_login(str(u["tenant_id"]), str(u["id"]), "login.failed", email)
        return None
    _reset_throttle(ident)
    pg_exec("UPDATE users SET last_login_at = now() WHERE id = %s", (u["id"],))
    _audit_login(str(u["tenant_id"]), str(u["id"]), "login.success", email)
    return {
        "user_id": str(u["id"]), "tenant_id": str(u["tenant_id"]),
        "role": u["role"] or "analyst",
        "display_name": u["display_name"] or u["email"], "email": u["email"],
    }
