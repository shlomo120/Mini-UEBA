"""Admin views API: connectors, source health, imports, rule settings.

Kept on a separate router (and, in the UI, separate pages) so operational config
never mixes into the analyst investigation flow.
"""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..deps import Principal, principal, require_admin
from ..services import connectors as conn
from ..services import queries

router = APIRouter(prefix="/api/v1", tags=["admin"])


# --- connectors -------------------------------------------------------------

class ConnectorBody(BaseModel):
    source_type: str
    name: str
    label: Optional[str] = None
    vendor: Optional[str] = None
    product: Optional[str] = None
    parser_profile_id: Optional[str] = None
    config: Optional[dict] = None
    tags: Optional[List[str]] = None
    rate_limit_per_min: Optional[int] = None
    sample_payload: Optional[str] = None
    enabled: bool = True
    secret_ref: Optional[str] = None
    credential_type: Optional[str] = None
    credential_metadata: Optional[dict] = None


@router.get("/connectors")
def list_connectors(p: Principal = Depends(principal)) -> dict:
    return {"connectors": conn.list_connectors(p.tenant_id)}


@router.get("/connectors/{connector_id}")
def get_connector(connector_id: str, p: Principal = Depends(principal)) -> dict:
    c = conn.get_connector(p.tenant_id, connector_id)
    if not c:
        raise HTTPException(status_code=404, detail="connector not found")
    return c


@router.post("/connectors", status_code=201)
def create_connector(body: ConnectorBody, p: Principal = Depends(principal)) -> dict:
    cid = conn.create_connector(p.tenant_id, body.model_dump(), created_by=p.user_id)
    return {"id": cid}


@router.put("/connectors/{connector_id}")
def update_connector(connector_id: str, body: ConnectorBody, p: Principal = Depends(principal)) -> dict:
    conn.update_connector(p.tenant_id, connector_id, body.model_dump())
    return {"ok": True}


@router.post("/connectors/{connector_id}/enabled")
def set_enabled(connector_id: str, enabled: bool, p: Principal = Depends(principal)) -> dict:
    conn.set_enabled(p.tenant_id, connector_id, enabled)
    return {"ok": True}


@router.delete("/connectors/{connector_id}")
def delete_connector(connector_id: str, p: Principal = Depends(principal)) -> dict:
    conn.delete_connector(p.tenant_id, connector_id)
    return {"ok": True}


class TestEvent(BaseModel):
    source_type: str
    payload: str
    parser_name: Optional[str] = None


@router.post("/connectors/test-event")
def test_event(body: TestEvent, p: Principal = Depends(principal)) -> dict:
    return conn.test_event(body.source_type, body.payload, body.parser_name)


@router.get("/connectors/sample/{source_type}")
def sample(source_type: str, p: Principal = Depends(principal)) -> dict:
    return {"source_type": source_type, "payload": conn.sample_payload(source_type)}


# --- source health / imports / settings ------------------------------------

@router.get("/source-health")
def source_health(p: Principal = Depends(principal)) -> dict:
    return {"sources": queries.source_health(p.tenant_id)}


@router.post("/admin/maintenance/retention")
def run_retention(p: Principal = Depends(principal), apply: bool = False) -> dict:
    """Reconcile retention (per-tenant/source overrides + dead-letter + job pruning).
    Dry-run by default; pass ?apply=true to delete. Admin only. Runs through the
    same recorded/lock-protected path as the scheduler, so manual runs also appear
    in retention_runs and cannot overlap a scheduled run."""
    require_admin(p)
    from ..services.retention import run_and_record
    return run_and_record(trigger="manual", dry_run=not apply,
                          actor_user_id=p.user_id, tenant_id=p.tenant_id)


@router.get("/admin/maintenance/retention/runs")
def retention_runs(p: Principal = Depends(principal), limit: int = 20) -> dict:
    """Recent retention execution log (scheduled + manual) — outcomes, counts,
    failures. Admin only."""
    require_admin(p)
    from ..services.retention import recent_runs
    return {"runs": recent_runs(limit)}


@router.post("/admin/reports/deliver")
def deliver_report(kind: str, p: Principal = Depends(principal)) -> dict:
    """Generate <kind>.csv and drop it to object storage (admin). kind=alerts|events."""
    require_admin(p)
    from ..services import delivery
    if kind not in ("alerts", "events"):
        raise HTTPException(status_code=400, detail="kind must be alerts|events")
    return delivery.deliver(p.tenant_id, kind, trigger="manual", user_id=p.user_id)


@router.get("/admin/reports/deliveries")
def report_deliveries(p: Principal = Depends(principal), limit: int = 20) -> dict:
    require_admin(p)
    from ..services import archive, delivery
    return {"deliveries": delivery.recent(p.tenant_id, limit),
            "archive_backend": archive.describe(), "archive_enabled": archive.enabled()}


@router.get("/internal-health")
def internal_health(p: Principal = Depends(principal)) -> dict:
    """Phase 4 — internal platform component health (databases, services,
    collectors). Real probes; inferred/unknown where genuinely unavailable."""
    from ..services.platform_health import snapshot
    return {"components": snapshot()}


@router.get("/imports")
def imports(p: Principal = Depends(principal), limit: int = 50) -> dict:
    return {"jobs": queries.import_jobs(p.tenant_id, limit)}


# --- Phase 3: UI user management + visibility scopes (admin only) ---

class UserBody(BaseModel):
    email: str
    display_name: Optional[str] = None
    role: str = "analyst"
    status: Optional[str] = None
    password: Optional[str] = None


class PasswordBody(BaseModel):
    password: str


class ScopesBody(BaseModel):
    scopes: List[dict] = []


@router.get("/admin/users")
def list_users(p: Principal = Depends(principal)) -> dict:
    require_admin(p)
    from ..services import accounts
    return {"users": accounts.list_users(p.tenant_id)}


@router.get("/admin/users/{user_id}")
def get_user(user_id: str, p: Principal = Depends(principal)) -> dict:
    require_admin(p)
    from ..services import accounts
    u = accounts.get_user(p.tenant_id, user_id)
    if not u:
        raise HTTPException(status_code=404, detail="user not found")
    return u


@router.post("/admin/users", status_code=201)
def create_user(body: UserBody, p: Principal = Depends(principal)) -> dict:
    require_admin(p)
    from ..services import accounts
    return {"id": accounts.create_user(p.tenant_id, body.email, body.display_name or "",
                                        body.role, body.password, actor_user_id=p.user_id,
                                        actor_email=p.email)}


@router.post("/admin/users/{user_id}/password")
def set_password(user_id: str, body: PasswordBody, p: Principal = Depends(principal)) -> dict:
    require_admin(p)
    from ..services import accounts
    accounts.set_password(p.tenant_id, user_id, body.password, actor_user_id=p.user_id,
                          actor_email=p.email)
    return {"ok": True}


@router.put("/admin/users/{user_id}")
def update_user(user_id: str, body: UserBody, p: Principal = Depends(principal)) -> dict:
    require_admin(p)
    from ..services import accounts
    accounts.update_user(p.tenant_id, user_id, body.display_name, body.role, body.status,
                         actor_user_id=p.user_id, actor_email=p.email)
    return {"ok": True}


@router.post("/admin/users/{user_id}/unlock")
def unlock_user(user_id: str, p: Principal = Depends(principal)) -> dict:
    """Clear a failed-login lockout for a user (admin recovery path)."""
    require_admin(p)
    from ..services import accounts
    ok = accounts.unlock(p.tenant_id, user_id, actor_user_id=p.user_id, actor_email=p.email)
    if not ok:
        raise HTTPException(status_code=404, detail="user not found")
    return {"ok": True}


@router.post("/admin/users/{user_id}/scopes")
def set_scopes(user_id: str, body: ScopesBody, p: Principal = Depends(principal)) -> dict:
    require_admin(p)
    from ..services import accounts
    return {"count": accounts.set_scopes(user_id, body.scopes, actor_user_id=p.user_id,
                                         tenant_id=p.tenant_id, actor_email=p.email)}


@router.get("/settings/rules")
def get_rules(p: Principal = Depends(principal)) -> dict:
    """Rule settings = ported defaults merged with per-tenant overrides. `schema`
    describes the extensible extra settings so the UI renders them generically."""
    from ..services import settings as settings_svc
    return {"rules": settings_svc.get_rules(p.tenant_id), "schema": settings_svc.settings_schema()}


class RuleSettingsBody(BaseModel):
    rules: List[dict] = []


@router.put("/settings/rules")
def put_rules(body: RuleSettingsBody, p: Principal = Depends(principal)) -> dict:
    """Persist per-tenant rule overrides (admin). The detection worker applies
    them on its next cycle."""
    require_admin(p)
    from ..services import settings as settings_svc
    return settings_svc.save_rules(p.tenant_id, body.rules, p.user_id)
