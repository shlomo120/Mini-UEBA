"""UI user management + visibility scopes (Phase 3).

Persists to the existing `users` table (+ `roles`, `user_scopes`). Roles are
get-or-created as system roles. NOTE: password login for managed users is not
wired yet (php-web still uses the dev auth provider); these records + scopes are
the groundwork + enforcement data. Created users get a disabled password hash.
"""
from __future__ import annotations

import json
import logging
import uuid
from typing import Dict, List, Optional

from ..db import pg_exec, pg_query

log = logging.getLogger("api.accounts")

VALID_ROLES = ("admin", "analyst", "viewer")
VALID_SCOPE_TYPES = ("source_type", "host", "cidr", "connector")


def _audit(tenant_id: Optional[str], actor_user_id: Optional[str], action: str,
           target_id: Optional[str], detail: Dict, actor_email: Optional[str] = None) -> None:
    """Record an admin account action. actor_user_id resolves to the real users.id
    for a persisted admin, or NULL for the dev-bootstrap admin — in which case
    actor_email still records who acted (honest + bounded). Never blocks the op."""
    try:
        pg_exec(
            "INSERT INTO audit_log (tenant_id, actor_user_id, actor_email, action, target_type, target_id, detail) "
            "VALUES (%s, (SELECT id FROM users WHERE id = %s), %s, %s, 'user', %s, %s)",
            (tenant_id, actor_user_id, actor_email, action, target_id, json.dumps(detail)),
        )
    except Exception as exc:  # noqa: BLE001
        log.warning("account audit write failed: %s", exc)


def _ensure_role(name: str) -> str:
    if name not in VALID_ROLES:
        name = "analyst"
    rows = pg_query("SELECT id FROM roles WHERE name = %s AND tenant_id IS NULL", (name,))
    if rows:
        return rows[0]["id"]
    rid = str(uuid.uuid4())
    pg_exec("INSERT INTO roles (id, tenant_id, name, is_system) VALUES (%s, NULL, %s, true) "
            "ON CONFLICT (tenant_id, name) DO NOTHING", (rid, name))
    rows = pg_query("SELECT id FROM roles WHERE name = %s AND tenant_id IS NULL", (name,))
    return rows[0]["id"]


def list_users(tenant_id: str) -> List[Dict]:
    return pg_query(
        """
        SELECT u.id, u.email, u.display_name, u.status, r.name AS role, u.created_at,
               (SELECT count(*) FROM user_scopes s WHERE s.user_id = u.id) AS scope_count
          FROM users u LEFT JOIN roles r ON r.id = u.role_id
         WHERE u.tenant_id = %s ORDER BY u.created_at DESC
        """,
        (tenant_id,),
    )


def get_user(tenant_id: str, user_id: str) -> Optional[Dict]:
    rows = pg_query(
        "SELECT u.id, u.email, u.display_name, u.status, r.name AS role "
        "FROM users u LEFT JOIN roles r ON r.id = u.role_id "
        "WHERE u.tenant_id = %s AND u.id = %s", (tenant_id, user_id))
    if not rows:
        return None
    user = rows[0]
    user["scopes"] = pg_query(
        "SELECT id, scope_type, scope_value FROM user_scopes WHERE user_id = %s ORDER BY scope_type",
        (user_id,))
    return user


def create_user(tenant_id: str, email: str, display_name: str, role: str,
                password: Optional[str] = None, actor_user_id: Optional[str] = None,
                actor_email: Optional[str] = None) -> str:
    from .auth import hash_password
    uid = str(uuid.uuid4())
    pwhash = hash_password(password) if password else "!disabled"
    pg_exec(
        "INSERT INTO users (id, tenant_id, email, password_hash, display_name, role_id, status) "
        "VALUES (%s, %s, %s, %s, %s, %s, 'active')",
        (uid, tenant_id, email, pwhash, display_name or email, _ensure_role(role)),
    )
    _audit(tenant_id, actor_user_id, "user.create", uid,
           {"email": email, "role": role, "password_set": bool(password)}, actor_email)
    return uid


def set_password(tenant_id: str, user_id: str, password: str,
                 actor_user_id: Optional[str] = None, actor_email: Optional[str] = None) -> None:
    from .auth import hash_password
    pg_exec("UPDATE users SET password_hash = %s WHERE tenant_id = %s AND id = %s",
            (hash_password(password), tenant_id, user_id))
    # never log the password itself — only that it was reset
    _audit(tenant_id, actor_user_id, "user.password_reset", user_id, {}, actor_email)


def update_user(tenant_id: str, user_id: str, display_name: Optional[str],
                role: Optional[str], status: Optional[str],
                actor_user_id: Optional[str] = None, actor_email: Optional[str] = None) -> None:
    role_id = _ensure_role(role) if role else None
    pg_exec(
        """
        UPDATE users SET display_name = COALESCE(%s, display_name),
                         role_id = COALESCE(%s, role_id),
                         status = COALESCE(%s, status)
         WHERE tenant_id = %s AND id = %s
        """,
        (display_name, role_id, status, tenant_id, user_id),
    )
    # status changes (enable/disable) are the security-relevant ones — audit them.
    action = "user.update"
    if status in ("active", "disabled", "suspended"):
        action = "user.enable" if status == "active" else "user.disable"
    _audit(tenant_id, actor_user_id, action, user_id,
           {"display_name": display_name, "role": role, "status": status}, actor_email)


def unlock(tenant_id: str, user_id: str, actor_user_id: Optional[str] = None,
           actor_email: Optional[str] = None) -> bool:
    """Admin recovery: clear a failed-login lockout for a user (by email)."""
    from .auth import clear_lock
    rows = pg_query("SELECT email FROM users WHERE tenant_id = %s AND id = %s", (tenant_id, user_id))
    if not rows:
        return False
    clear_lock(rows[0]["email"])
    _audit(tenant_id, actor_user_id, "user.unlock", user_id, {"email": rows[0]["email"]}, actor_email)
    return True


def set_scopes(user_id: str, scopes: List[Dict], actor_user_id: Optional[str] = None,
               tenant_id: Optional[str] = None, actor_email: Optional[str] = None) -> int:
    pg_exec("DELETE FROM user_scopes WHERE user_id = %s", (user_id,))
    n = 0
    for s in scopes:
        st, sv = s.get("scope_type"), (s.get("scope_value") or "").strip()
        if st in VALID_SCOPE_TYPES and sv:
            pg_exec("INSERT INTO user_scopes (user_id, scope_type, scope_value) VALUES (%s,%s,%s) "
                    "ON CONFLICT (user_id, scope_type, scope_value) DO NOTHING", (user_id, st, sv))
            n += 1
    _audit(tenant_id, actor_user_id, "user.scopes_set", user_id, {"count": n}, actor_email)
    return n
