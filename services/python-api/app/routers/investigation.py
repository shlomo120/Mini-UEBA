"""Investigation views API: dashboard, events, alerts, correlation, users."""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel

from ..deps import Principal, principal, require_admin
from ..services import detections, queries

router = APIRouter(prefix="/api/v1", tags=["investigation"])


@router.get("/reports/{kind}.csv")
def report_csv(kind: str, p: Principal = Depends(principal)) -> Response:
    """Server-side CSV export (scope-applied). kind = alerts | events."""
    from ..services import reports
    if kind == "alerts":
        body = reports.alerts_csv(p.tenant_id, p.user_id, p.role)
    elif kind == "events":
        body = reports.events_csv(p.tenant_id, p.user_id, p.role)
    else:
        raise HTTPException(status_code=404, detail="unknown report")
    return Response(content=body, media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{kind}.csv"'})


@router.get("/live/summary")
def live_summary(p: Principal = Depends(principal)) -> dict:
    """Lightweight poll target for the UI live-refresh indicator. Event/alert
    counts are scope-filtered so a restricted user's poll numbers match their view."""
    from ..services.scoping import alert_filter, event_filter, load_effective_scopes
    scopes = load_effective_scopes(p.user_id, p.role)
    esql, eparams = event_filter(scopes)
    asql, aparams = alert_filter(scopes)
    # Source-system health is operational metadata — only surfaced to unrestricted
    # users (admins / no-scope). Restricted users get no health map (Phase 6).
    return queries.live_summary(p.tenant_id, esql, eparams, asql, aparams,
                                include_health=scopes is None)


@router.get("/dashboard/summary")
def dashboard(p: Principal = Depends(principal)) -> dict:
    from ..services.scoping import event_filter, load_effective_scopes
    scopes = load_effective_scopes(p.user_id, p.role)
    esql, eparams = event_filter(scopes)
    if scopes:
        top_users = queries.top_entities_scoped(p.tenant_id, "user", esql, eparams, 10)
        top_hosts = queries.top_entities_scoped(p.tenant_id, "host", esql, eparams, 10)
    else:
        top_users = queries.top_entities(p.tenant_id, "user", 10)
        top_hosts = queries.top_entities(p.tenant_id, "host", 10)
    unrestricted = scopes is None
    return {
        # dashboard_summary aggregates (severity counts + ingest sparkline) use the
        # same event scope filter as the row-level events view — no count leakage.
        "summary": queries.dashboard_summary(p.tenant_id, esql, eparams),
        "top_users": top_users,
        "top_hosts": top_hosts,
        "recent_alerts": detections.list_alerts(p.tenant_id, scopes=scopes)[:10],
        # Source health is operational metadata: shown only to unrestricted users
        # (admins / no-scope). Restricted users get an honest "not shown" state.
        "source_health": queries.source_health(p.tenant_id) if unrestricted else [],
        "source_health_restricted": not unrestricted,
    }


@router.get("/events")
def events(
    p: Principal = Depends(principal),
    frm: Optional[str] = None, to: Optional[str] = None,
    severity: Optional[str] = None, category: Optional[str] = None,
    source_type: Optional[str] = None, channel: Optional[str] = None,
    q: Optional[str] = None, limit: int = 100, offset: int = 0,
    include_muted: bool = False, flagged: bool = False,
) -> dict:
    filters = {"from": frm, "to": to, "severity": severity, "category": category,
               "source_type": source_type, "channel": channel, "q": q, "flagged": flagged}
    from ..services.scoping import event_filter, load_effective_scopes
    ssql, sparams = event_filter(load_effective_scopes(p.user_id, p.role))
    return {
        "events": queries.list_events(p.tenant_id, filters, limit, offset, ssql, sparams,
                                      include_muted=include_muted),
        "facets": queries.event_facets(p.tenant_id, scope_sql=ssql, scope_params=sparams),
        "limit": limit, "offset": offset,
    }


@router.get("/events/{event_uid}")
def event_detail(event_uid: str, p: Principal = Depends(principal)) -> dict:
    from ..services.suppressions import load as load_suppressions
    if event_uid in load_suppressions(p.tenant_id)["deleted_event"]:
        raise HTTPException(status_code=404, detail="event deleted")
    ev = queries.get_event(p.tenant_id, event_uid)
    if not ev:
        raise HTTPException(status_code=404, detail="event not found")
    return ev


@router.get("/alerts")
def alerts(p: Principal = Depends(principal), severity: Optional[str] = None,
           rule: Optional[str] = None, include_muted: bool = False) -> dict:
    from ..services.scoping import load_effective_scopes
    return {"alerts": detections.list_alerts(p.tenant_id, severity, rule,
                                             load_effective_scopes(p.user_id, p.role),
                                             include_muted=include_muted)}


class SuppressBody(BaseModel):
    action: str  # 'deleted' | 'muted'
    reason: Optional[str] = None
    muted_minutes: Optional[int] = None


def _suppress(item_type: str, item_id: str, body: SuppressBody, p: Principal) -> dict:
    from ..services import suppressions
    if body.action == "deleted":
        require_admin(p)  # soft-delete is admin-only (destructive intent)
    elif body.action != "muted":
        raise HTTPException(status_code=400, detail="action must be 'deleted' or 'muted'")
    return suppressions.suppress(p.tenant_id, item_type, item_id, body.action,
                                 body.reason, body.muted_minutes, p.user_id)


@router.post("/alerts/{alert_id}/suppress")
def suppress_alert(alert_id: str, body: SuppressBody, p: Principal = Depends(principal)) -> dict:
    return _suppress("alert", alert_id, body, p)


@router.post("/alerts/{alert_id}/restore")
def restore_alert(alert_id: str, p: Principal = Depends(principal)) -> dict:
    from ..services import suppressions
    return suppressions.restore(p.tenant_id, "alert", alert_id, p.user_id)


@router.post("/events/{event_uid}/suppress")
def suppress_event(event_uid: str, body: SuppressBody, p: Principal = Depends(principal)) -> dict:
    return _suppress("event", event_uid, body, p)


@router.post("/events/{event_uid}/restore")
def restore_event(event_uid: str, p: Principal = Depends(principal)) -> dict:
    from ..services import suppressions
    return suppressions.restore(p.tenant_id, "event", event_uid, p.user_id)


class FlagBody(BaseModel):
    note: Optional[str] = None


@router.post("/events/{event_uid}/flag")
def flag_event(event_uid: str, body: FlagBody = FlagBody(), p: Principal = Depends(principal)) -> dict:
    """Manual promotion: flag an event as an incident/event of interest (reversible)."""
    from ..services import flags
    return flags.flag(p.tenant_id, event_uid, body.note, p.user_id)


@router.post("/events/{event_uid}/unflag")
def unflag_event(event_uid: str, p: Principal = Depends(principal)) -> dict:
    from ..services import flags
    return flags.unflag(p.tenant_id, event_uid, p.user_id)


class BulkFlagBody(BaseModel):
    ids: List[str]
    flag: bool = True   # True = flag as incident, False = unflag


@router.post("/events/bulk-flag")
def bulk_flag(body: BulkFlagBody, p: Principal = Depends(principal)) -> dict:
    from ..services import flags
    ids = [i for i in (body.ids or []) if i][:2000]
    for uid in ids:
        (flags.flag if body.flag else flags.unflag)(p.tenant_id, uid, user_id=p.user_id)
    return {"ok": True, "count": len(ids), "flag": body.flag}


@router.get("/suppressions")
def list_suppressions(p: Principal = Depends(principal), item_type: Optional[str] = None) -> dict:
    from ..services import suppressions
    return {"suppressions": suppressions.list_suppressions(p.tenant_id, item_type)}


class DraftBody(BaseModel):
    ids: List[str]


@router.post("/draft")
def draft_message(body: DraftBody, p: Principal = Depends(principal)) -> dict:
    """Quick message drafting for one/many events — scope-applied, correlation-aware
    (email + WhatsApp drafts). Draft/copy only; no outbound sending."""
    from ..services import drafting
    return drafting.draft(p.tenant_id, [i for i in (body.ids or []) if i], p.user_id, p.role)


class BulkSuppressBody(BaseModel):
    item_type: str            # 'alert' | 'event'
    ids: List[str]
    action: str               # 'deleted' | 'muted'
    reason: Optional[str] = None
    muted_minutes: Optional[int] = None


@router.post("/bulk/suppress")
def bulk_suppress(body: BulkSuppressBody, p: Principal = Depends(principal)) -> dict:
    """Apply mute/delete to a SELECTED SET (multi-select bulk action). Delete is
    admin-only; each item is suppressed + audited individually (per-item audit)."""
    from ..services import suppressions
    if body.item_type not in ("alert", "event"):
        raise HTTPException(status_code=400, detail="item_type must be alert|event")
    if body.action == "deleted":
        require_admin(p)
    elif body.action != "muted":
        raise HTTPException(status_code=400, detail="action must be deleted|muted")
    ids = [i for i in (body.ids or []) if i][:2000]  # cap to keep it bounded
    ok = 0
    for item_id in ids:
        try:
            suppressions.suppress(p.tenant_id, body.item_type, item_id, body.action,
                                  body.reason, body.muted_minutes, p.user_id)
            ok += 1
        except Exception:  # noqa: BLE001 — skip a bad id, continue the batch
            pass
    return {"ok": True, "requested": len(ids), "applied": ok, "action": body.action}


class BulkRestoreBody(BaseModel):
    item_type: str
    ids: List[str]


@router.post("/bulk/restore")
def bulk_restore(body: BulkRestoreBody, p: Principal = Depends(principal)) -> dict:
    from ..services import suppressions
    if body.item_type not in ("alert", "event"):
        raise HTTPException(status_code=400, detail="item_type must be alert|event")
    ids = [i for i in (body.ids or []) if i][:2000]
    for item_id in ids:
        suppressions.restore(p.tenant_id, body.item_type, item_id, p.user_id)
    return {"ok": True, "restored": len(ids)}


@router.get("/alerts/{alert_id}")
def alert_detail(alert_id: str, p: Principal = Depends(principal)) -> dict:
    from ..services.suppressions import load as load_suppressions
    if alert_id in load_suppressions(p.tenant_id)["deleted_alert"]:
        raise HTTPException(status_code=404, detail="alert deleted")
    detail = detections.alert_detail(p.tenant_id, alert_id)
    if not detail:
        raise HTTPException(status_code=404, detail="alert not found")
    return detail


class Disposition(BaseModel):
    disposition: str
    assigned_to: Optional[str] = None


@router.put("/alerts/{alert_id}/disposition")
def set_disposition(alert_id: str, body: Disposition, p: Principal = Depends(principal)) -> dict:
    detections.set_disposition(p.tenant_id, alert_id, body.disposition, body.assigned_to, p.user_id)
    return {"ok": True}


class CorrelationRequest(BaseModel):
    event_id: str
    pivots: List[str] = ["user", "ip"]
    window_minutes: int = 5
    timeline_bucket_minutes: int = 0


@router.post("/correlation")
def correlation(body: CorrelationRequest, p: Principal = Depends(principal)) -> dict:
    from ..services.scoping import event_filter, load_effective_scopes
    ssql, sparams = event_filter(load_effective_scopes(p.user_id, p.role))
    resp = detections.run_correlation(p.tenant_id, body.event_id, body.pivots,
                                      body.window_minutes, body.timeline_bucket_minutes,
                                      ssql, sparams)
    if resp is None:
        raise HTTPException(status_code=404, detail="anchor event not found or out of scope")
    return resp


@router.get("/entities")
def entities(p: Principal = Depends(principal), entity_type: str = "user", limit: int = 25) -> dict:
    from ..services.scoping import event_filter, load_effective_scopes
    scopes = load_effective_scopes(p.user_id, p.role)
    if scopes:  # restricted user: derive top entities from scope-filtered events
        ssql, sparams = event_filter(scopes)
        return {"entities": queries.top_entities_scoped(p.tenant_id, entity_type, ssql, sparams, limit)}
    return {"entities": queries.top_entities(p.tenant_id, entity_type, limit)}


def _entity_detail(tenant_id: str, entity_type: str, value: str, scopes=None) -> dict:
    # Events and detections use different column names, so build each filter
    # from the same scopes with the right builder.
    from ..services.scoping import event_filter
    esql, eparams = event_filter(scopes)
    key = f"{entity_type}:{value}"
    timeline = queries.entity_timeline(tenant_id, key, scope_sql=esql, scope_params=eparams)
    related = [a for a in detections.list_alerts(tenant_id, scopes=scopes)
               if key in (a.get("entity_keys") or [])
               or a.get("primary_entity_value") == value
               or (entity_type == "user" and a.get("affected_user") == value)
               or (entity_type == "host" and a.get("affected_host") == value)]
    return {"entity_type": entity_type, "entity_value": value, "user": value,
            "timeline": timeline, "related_alerts": related}


@router.get("/entities/{entity_type}/{value}")
def entity_detail_typed(entity_type: str, value: str, p: Principal = Depends(principal)) -> dict:
    from ..services.scoping import load_effective_scopes
    return _entity_detail(p.tenant_id, entity_type, value, load_effective_scopes(p.user_id, p.role))


@router.get("/entities/{user}")  # back-compat / untyped: resolve type from the data
def entity_detail(user: str, p: Principal = Depends(principal)) -> dict:
    from ..services.scoping import event_filter, load_effective_scopes
    scopes = load_effective_scopes(p.user_id, p.role)
    esql, eparams = event_filter(scopes)
    etype = queries.resolve_entity_type(p.tenant_id, user, esql, eparams) or "user"
    return _entity_detail(p.tenant_id, etype, user, scopes)
