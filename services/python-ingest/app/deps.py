"""Auth dependencies.

Two trust models:
- Internal token (X-Internal-Token or Authorization: Bearer <INTERNAL_API_TOKEN>):
  used by php-web when it proxies a file upload. The tenant is taken from the
  X-Tenant-Id header (php-web is trusted to set it after authenticating the user).
- Webhook API key (Authorization: Bearer <key> or X-API-Key): used by external
  senders. The key is looked up in api_keys by prefix + sha256 hash; the tenant
  is whatever the key belongs to. Prohibited/irreversible actions never happen
  here — this endpoint only ingests data.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Optional

from fastapi import Header, HTTPException

from services.common.clients.postgres import cursor
from services.common.config import CONFIG


def require_internal_token(
    authorization: Optional[str] = Header(default=None),
    x_internal_token: Optional[str] = Header(default=None),
    x_tenant_id: Optional[str] = Header(default=None),
) -> str:
    token = x_internal_token
    if not token and authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:]
    if token != CONFIG.internal_api_token:
        raise HTTPException(status_code=401, detail="invalid internal token")
    return x_tenant_id or CONFIG.default_tenant_id


@dataclass
class WebhookAuth:
    tenant_id: str
    connector_id: Optional[str]
    api_key_id: str


def _extract_key(authorization: Optional[str], x_api_key: Optional[str]) -> Optional[str]:
    if x_api_key:
        return x_api_key
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:]
    return None


def require_webhook_key(
    authorization: Optional[str] = Header(default=None),
    x_api_key: Optional[str] = Header(default=None),
) -> WebhookAuth:
    key = _extract_key(authorization, x_api_key)
    if not key:
        raise HTTPException(status_code=401, detail="missing API key")
    # Prefix is the part before the last underscore-delimited secret; we stored a
    # short prefix, so match on the leading segment.
    prefix = key.rsplit("_", 1)[0] if "_" in key else key[:8]
    key_hash = hashlib.sha256(key.encode()).hexdigest()
    with cursor() as cur:
        cur.execute(
            "SELECT id, tenant_id, key_hash, revoked_at FROM api_keys WHERE key_prefix=%s",
            (prefix,),
        )
        row = cur.fetchone()
    if not row or row[2] != key_hash:
        raise HTTPException(status_code=401, detail="invalid API key")
    if row[3] is not None:
        raise HTTPException(status_code=401, detail="revoked API key")
    return WebhookAuth(tenant_id=str(row[1]), connector_id=None, api_key_id=str(row[0]))
