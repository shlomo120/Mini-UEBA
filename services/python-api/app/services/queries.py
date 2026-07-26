"""Read queries for the investigation views: events, dashboard, entities.

Structured filters only — never a query language reaching the client. Mirrors the
current tool's Events/Users/Dashboard filters exactly.
"""
from __future__ import annotations

from typing import Dict, List, Optional

from ..db import ch_query, pg_query

# event_time returned as native DateTime (FastAPI serializes to ISO in JSON).
# Aliasing toString(...) AS event_time would shadow the column in WHERE/ORDER BY.
_EVENT_COLS = (
    "event_uid, event_time, source_type, source_subtype, "
    "severity, category, title, host, user, src_ip, dst_ip, event_id, "
    "windows_event_id, channel, provider, message"
)


def list_events(tenant_id: str, filters: Dict, limit: int = 100, offset: int = 0,
                scope_sql: str = "", scope_params: Dict = None,
                include_muted: bool = False) -> List[Dict]:
    from .suppressions import load as load_suppressions
    where = ["tenant_id = {tenant:String}"]
    params: Dict = {"tenant": tenant_id, "lim": limit, "off": offset}
    if scope_params:
        params.update(scope_params)
    # Soft-suppression: exclude deleted events always; muted unless include_muted.
    sup = load_suppressions(tenant_id)
    excl = set(sup["deleted_event"]) | (set() if include_muted else set(sup["muted_event"]))
    from .suppressions import exclusion_sql
    sup_sql, sup_params = exclusion_sql("event_uid", excl, "supx")
    params.update(sup_params)
    muted_ids = sup["muted_event"]
    # Phase 3: incident flags — mark rows, and optionally restrict to flagged only.
    from .flags import load as load_flags
    flagged_ids = load_flags(tenant_id)
    if filters.get("flagged") and flagged_ids:
        from .suppressions import exclusion_sql as _excl  # reuse: keep only flagged
        # build an IN filter (only flagged); if none flagged the list is empty
        params["_flg"] = list(flagged_ids)
        where.append("event_uid IN {_flg:Array(String)}")
    elif filters.get("flagged"):
        where.append("0")  # flagged filter on, but nothing flagged -> empty
    if filters.get("from"):
        where.append("event_time >= {frm:DateTime64(3)}"); params["frm"] = filters["from"]
    if filters.get("to"):
        where.append("event_time <= {to:DateTime64(3)}"); params["to"] = filters["to"]
    for col in ("severity", "category", "source_type"):
        if filters.get(col):
            where.append(f"{col} = {{{col}:String}}"); params[col] = filters[col]
    if filters.get("channel"):
        where.append("channel = {channel:String}"); params["channel"] = filters["channel"]
    if filters.get("q"):
        where.append("(host = {q:String} OR user = {q:String} OR src_ip = {q:String} "
                     "OR positionCaseInsensitive(message, {q:String}) > 0)")
        params["q"] = filters["q"]
    sql = (f"SELECT {_EVENT_COLS} FROM ueba.normalized_events "
           f"WHERE {' AND '.join(where)}{scope_sql}{sup_sql} ORDER BY event_time DESC "
           f"LIMIT {{lim:UInt32}} OFFSET {{off:UInt32}}")
    rows = ch_query(sql, params)
    for r in rows:
        if include_muted and muted_ids and r.get("event_uid") in muted_ids:
            r["suppressed"] = "muted"
        if r.get("event_uid") in flagged_ids:
            r["incident"] = True  # Phase 3: manual incident flag
    return rows


def get_event(tenant_id: str, event_uid: str) -> Optional[Dict]:
    rows = ch_query(
        f"SELECT {_EVENT_COLS}, raw_event, normalized_json, entity_keys, correlation_keys "
        "FROM ueba.normalized_events WHERE tenant_id = {tenant:String} "
        "AND event_uid = {uid:String} LIMIT 1",
        {"tenant": tenant_id, "uid": event_uid},
    )
    if not rows:
        return None
    from .flags import is_flagged
    rows[0]["incident"] = is_flagged(tenant_id, event_uid)  # Phase 3
    return rows[0]


def event_facets(tenant_id: str, hours: int = 0,
                 scope_sql: str = "", scope_params: Dict = None) -> Dict:
    """Distinct values for the filter selectors (categories / sources / channels).

    Computed over the SAME population the events list shows — i.e. NOT restricted
    to a 24h window (the list is unbounded). A fixed 24h window previously left the
    dropdowns empty when the data was older than a day (root cause of the "nothing
    to choose from" bug). Pass hours>0 to opt back into a window. Scope-filtered so
    a restricted user's options never reveal out-of-scope source_types/channels.
    """
    base = {"tenant": tenant_id, "h": hours}
    if scope_params:
        base.update(scope_params)
    window = " AND event_time >= now() - INTERVAL {h:UInt32} HOUR" if hours and hours > 0 else ""

    def distinct(col):
        rows = ch_query(
            f"SELECT {col} AS v, count() AS c FROM ueba.normalized_events "
            f"WHERE tenant_id = {{tenant:String}}{window}{scope_sql} "
            f"GROUP BY {col} ORDER BY c DESC LIMIT 100",
            dict(base),
        )
        return [r for r in rows if r["v"]]
    return {
        "categories": distinct("category"),
        "source_types": distinct("source_type"),
        "channels": distinct("channel"),
    }


def dashboard_summary(tenant_id: str, scope_sql: str = "", scope_params: Dict = None) -> Dict:
    """Event-volume aggregates for the dashboard. Scope-filtered so severity counts
    and the ingest sparkline only reflect events the caller is allowed to see, and
    suppression-filtered so deleted/muted events don't inflate active counts."""
    from .suppressions import exclusion_sql, load as load_suppressions
    params = {"tenant": tenant_id}
    if scope_params:
        params.update(scope_params)
    sup = load_suppressions(tenant_id)
    sup_sql, sup_params = exclusion_sql(
        "event_uid", set(sup["deleted_event"]) | set(sup["muted_event"]), "supx")
    params.update(sup_params)
    counts = ch_query(
        "SELECT severity, count() AS c FROM ueba.normalized_events "
        "WHERE tenant_id = {tenant:String} AND event_time >= now() - INTERVAL 24 HOUR "
        f"{scope_sql}{sup_sql} GROUP BY severity",
        dict(params),
    )
    by_sev = {r["severity"]: r["c"] for r in counts}
    total = sum(by_sev.values())
    ingest = ch_query(
        "SELECT toStartOfHour(event_time) AS hour, count() AS c FROM ueba.normalized_events "
        "WHERE tenant_id = {tenant:String} AND event_time >= now() - INTERVAL 24 HOUR "
        f"{scope_sql}{sup_sql} GROUP BY hour ORDER BY hour",
        dict(params),
    )
    return {"events_24h": total, "by_severity": by_sev, "ingest_by_hour": ingest}


def top_entities(tenant_id: str, entity_type: str = "user", limit: int = 10) -> List[Dict]:
    return ch_query(
        "SELECT entity_value, sum(event_count) AS events, sum(alert_count) AS alerts, "
        "max(max_severity) AS max_severity, max(last_seen) AS last_seen "
        "FROM ueba.top_entities_rollups "
        "WHERE tenant_id = {tenant:String} AND entity_type = {et:String} "
        "AND bucket_start >= today() - 7 "
        "GROUP BY entity_value ORDER BY alerts DESC, events DESC LIMIT {lim:UInt32}",
        {"tenant": tenant_id, "et": entity_type, "lim": limit},
    )


def live_summary(tenant_id: str, ev_sql: str = "", ev_params: Dict = None,
                 al_sql: str = "", al_params: Dict = None, include_health: bool = True) -> Dict:
    """Cheap aggregates for the live-refresh poller: counts + latest timestamps
    so the UI can detect new data without re-fetching full lists. count()/max()
    are metadata-cheap in ClickHouse. Event/alert counts are scope-filtered so the
    poller's headline numbers match what the caller can actually see."""
    from .suppressions import exclusion_sql, load as load_suppressions
    sup = load_suppressions(tenant_id)
    ev_excl, ev_excl_p = exclusion_sql(
        "event_uid", set(sup["deleted_event"]) | set(sup["muted_event"]), "evx")
    al_excl, al_excl_p = exclusion_sql(
        "id", set(sup["deleted_alert"]) | set(sup["muted_alert"]), "alx")
    ep = {"t": tenant_id}
    if ev_params:
        ep.update(ev_params)
    ep.update(ev_excl_p)
    ap = {"t": tenant_id}
    if al_params:
        ap.update(al_params)
    ap.update(al_excl_p)
    ev = ch_query("SELECT count() AS n, toString(max(event_time)) AS latest "
                  f"FROM ueba.normalized_events WHERE tenant_id = {{t:String}}{ev_sql}{ev_excl}", dict(ep))
    al = ch_query("SELECT count() AS n, toString(max(last_seen)) AS latest "
                  f"FROM ueba.detections FINAL WHERE tenant_id = {{t:String}}{al_sql}{al_excl}", dict(ap))
    sev = ch_query("SELECT severity, count() AS c FROM ueba.detections FINAL "
                   f"WHERE tenant_id = {{t:String}}{al_sql}{al_excl} GROUP BY severity", dict(ap))
    # Source-system health map only for unrestricted callers (Phase 6) — restricted
    # users must not learn the tenant's source inventory/health.
    health = pg_query(
        "SELECT COALESCE(h.status,'unknown') AS status, count(*) AS c "
        "FROM source_systems s LEFT JOIN source_health h ON h.source_system_id = s.id "
        "WHERE s.tenant_id = %s GROUP BY 1", (tenant_id,)) if include_health else []
    from datetime import datetime, timezone
    return {
        "events": {"count": ev[0]["n"] if ev else 0, "latest": ev[0]["latest"] if ev else ""},
        "alerts": {"count": al[0]["n"] if al else 0, "latest": al[0]["latest"] if al else "",
                   "by_severity": {r["severity"]: r["c"] for r in sev}},
        "health": {r["status"]: r["c"] for r in health},
        "health_restricted": not include_health,
        "server_time": datetime.now(timezone.utc).isoformat(),
    }


def resolve_entity_type(tenant_id: str, value: str,
                        scope_sql: str = "", scope_params: Dict = None) -> Optional[str]:
    """Infer whether `value` is a user/host/ip by which entity_key prefix actually
    has events. Fixes host/ip drilldown opened via the untyped /entities/{value}
    path (which otherwise assumed 'user'). Returns the prefix with the most
    events, or None if the value appears nowhere. Scope-filtered so a restricted
    user cannot resolve the type of an entity outside their visibility."""
    params = {"t": tenant_id, "ku": f"user:{value}", "kh": f"host:{value}", "ki": f"ip:{value}"}
    if scope_params:
        params.update(scope_params)
    rows = ch_query(
        "SELECT "
        "countIf(has(entity_keys, {ku:String})) AS u, "
        "countIf(has(entity_keys, {kh:String})) AS h, "
        "countIf(has(entity_keys, {ki:String})) AS i "
        f"FROM ueba.normalized_events WHERE tenant_id = {{t:String}}{scope_sql}",
        params,
    )
    if not rows:
        return None
    counts = {"user": rows[0]["u"], "host": rows[0]["h"], "ip": rows[0]["i"]}
    best = max(counts, key=lambda k: counts[k])
    return best if counts[best] > 0 else None


def entity_timeline(tenant_id: str, entity_key: str, limit: int = 100,
                    scope_sql: str = "", scope_params: Dict = None) -> List[Dict]:
    """Timeline for any entity key (e.g. 'user:jsmith', 'host:WIN10', 'ip:1.2.3.4').
    Scope-filtered so a restricted user only sees events they're allowed to."""
    params = {"tenant": tenant_id, "key": entity_key, "lim": limit}
    if scope_params:
        params.update(scope_params)
    return ch_query(
        f"SELECT {_EVENT_COLS} FROM ueba.normalized_events "
        "WHERE tenant_id = {tenant:String} AND has(entity_keys, {key:String})"
        f"{scope_sql} ORDER BY event_time DESC LIMIT {{lim:UInt32}}",
        params,
    )


def user_timeline(tenant_id: str, user: str, limit: int = 100) -> List[Dict]:
    return entity_timeline(tenant_id, f"user:{user}", limit)


def top_entities_scoped(tenant_id: str, entity_type: str, scope_sql: str,
                        scope_params: Dict, limit: int = 25) -> List[Dict]:
    """Top entities computed directly from scope-filtered events (used when a user
    is restricted — the pre-aggregated rollups don't carry source/host/ip scope)."""
    params = {"tenant": tenant_id, "prefix": f"{entity_type}:", "lim": limit}
    if scope_params:
        params.update(scope_params)
    return ch_query(
        "SELECT substring(k, length({prefix:String}) + 1) AS entity_value, "
        "count() AS events, uniqExact(severity) AS _sv, max(severity) AS max_severity, "
        "max(event_time) AS last_seen, 0 AS alerts "
        "FROM ueba.normalized_events ARRAY JOIN entity_keys AS k "
        "WHERE tenant_id = {tenant:String} AND startsWith(k, {prefix:String})"
        f"{scope_sql} GROUP BY entity_value ORDER BY events DESC LIMIT {{lim:UInt32}}",
        params,
    )


def source_health(tenant_id: str) -> List[Dict]:
    return pg_query(
        """
        SELECT s.id, s.name, s.label, s.source_type, s.enabled,
               h.status, h.last_event_at, h.events_last_hour, h.events_last_24h,
               h.error_count_last_hour, h.noisy, h.last_error, h.updated_at
          FROM source_systems s
          LEFT JOIN source_health h ON h.source_system_id = s.id
         WHERE s.tenant_id = %s ORDER BY s.source_type, s.name
        """,
        (tenant_id,),
    )


def import_jobs(tenant_id: str, limit: int = 50) -> List[Dict]:
    return pg_query(
        """
        SELECT id, filename, status, event_count, events_ok, events_failed,
               events_deduped, error_message, source_type, parser_name,
               started_at, finished_at
          FROM file_import_jobs WHERE tenant_id = %s
         ORDER BY started_at DESC NULLS LAST LIMIT %s
        """,
        (tenant_id, limit),
    )
