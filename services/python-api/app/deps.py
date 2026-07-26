"""Auth dependency — the trusted BFF boundary.

python-api is not public. php-web authenticates the end user, then calls here
with the shared internal token plus signed context headers (X-Tenant-Id,
X-User-Id, X-Role). We trust those headers only when the token is valid; we do
not re-authenticate the user. See architecture.md §7.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from fastapi import Header, HTTPException

from services.common.config import CONFIG


@dataclass
class Principal:
    tenant_id: str
    user_id: Optional[str]
    role: str
    email: Optional[str] = None


def principal(
    authorization: Optional[str] = Header(default=None),
    x_internal_token: Optional[str] = Header(default=None),
    x_tenant_id: Optional[str] = Header(default=None),
    x_user_id: Optional[str] = Header(default=None),
    x_role: Optional[str] = Header(default="analyst"),
    x_user_email: Optional[str] = Header(default=None),
) -> Principal:
    token = x_internal_token
    if not token and authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:]
    if token != CONFIG.internal_api_token:
        raise HTTPException(status_code=401, detail="invalid internal token")
    return Principal(
        tenant_id=x_tenant_id or CONFIG.default_tenant_id,
        user_id=x_user_id,
        role=x_role or "analyst",
        email=x_user_email,
    )


def require_admin(p: Principal) -> Principal:
    if p.role not in ("admin",):
        raise HTTPException(status_code=403, detail="admin role required")
    return p


def require_internal(
    authorization: Optional[str] = Header(default=None),
    x_internal_token: Optional[str] = Header(default=None),
) -> bool:
    """Token-only gate for endpoints that run before a user session exists
    (e.g. /auth/login). Only php-web (which holds the internal token) can call."""
    token = x_internal_token
    if not token and authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:]
    if token != CONFIG.internal_api_token:
        raise HTTPException(status_code=401, detail="invalid internal token")
    return True
