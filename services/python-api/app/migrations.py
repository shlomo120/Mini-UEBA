"""Idempotent connector-management migrations, applied on python-api startup so
the connector model exists regardless of init order. Mirrors db/postgres/002_connectors.sql.
"""
from __future__ import annotations

import logging

from services.common.clients.postgres import cursor

log = logging.getLogger("api.migrations")

_STMTS = [
    # Phase 3 (settings extensibility): schema-driven extra rule params live here,
    # so new detection settings don't need a column/migration each time.
    "ALTER TABLE rule_configurations ADD COLUMN IF NOT EXISTS params JSONB NOT NULL DEFAULT '{}'",
    "ALTER TABLE source_systems ADD COLUMN IF NOT EXISTS label TEXT",
    "ALTER TABLE source_systems ADD COLUMN IF NOT EXISTS tags TEXT[] NOT NULL DEFAULT '{}'",
    "ALTER TABLE source_systems ADD COLUMN IF NOT EXISTS rate_limit_per_min INTEGER",
    "ALTER TABLE source_systems ADD COLUMN IF NOT EXISTS sample_payload TEXT",
    "ALTER TABLE source_systems ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now()",
    "ALTER TABLE source_health ADD COLUMN IF NOT EXISTS events_last_24h INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE source_health ADD COLUMN IF NOT EXISTS noisy BOOLEAN NOT NULL DEFAULT false",
    "ALTER TABLE source_health ADD COLUMN IF NOT EXISTS health_detail JSONB NOT NULL DEFAULT '{}'",
    "ALTER TABLE source_health DROP CONSTRAINT IF EXISTS source_health_status_check",
    "ALTER TABLE source_health DROP CONSTRAINT IF EXISTS sh_status_chk",
    ("ALTER TABLE source_health ADD CONSTRAINT sh_status_chk "
     "CHECK (status IN ('healthy','degraded','down','noisy','unknown'))"),
    # Phase 3: user visibility scopes.
    ("CREATE TABLE IF NOT EXISTS user_scopes ("
     " id UUID PRIMARY KEY DEFAULT gen_random_uuid(),"
     " user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,"
     " scope_type TEXT NOT NULL CHECK (scope_type IN ('source_type','host','cidr','connector')),"
     " scope_value TEXT NOT NULL,"
     " created_at TIMESTAMPTZ NOT NULL DEFAULT now(),"
     " UNIQUE (user_id, scope_type, scope_value))"),
    "CREATE INDEX IF NOT EXISTS idx_user_scopes_user ON user_scopes (user_id)",
    # Phase 7: real service heartbeats (worker/collectors write here each cycle).
    ("CREATE TABLE IF NOT EXISTS service_heartbeats ("
     " service TEXT PRIMARY KEY,"
     " last_beat TIMESTAMPTZ NOT NULL DEFAULT now(),"
     " detail JSONB NOT NULL DEFAULT '{}')"),
    # Hardening tables (mirror db/postgres/003_hardening.sql) — created here too so
    # audit logging (Phase 6) and retention (Phase 8) work regardless of init order.
    ("CREATE TABLE IF NOT EXISTS audit_log ("
     " id BIGSERIAL PRIMARY KEY, tenant_id UUID, actor_user_id UUID, actor_email TEXT,"
     " action TEXT NOT NULL, target_type TEXT, target_id TEXT,"
     " detail JSONB NOT NULL DEFAULT '{}', ip_address INET,"
     " created_at TIMESTAMPTZ NOT NULL DEFAULT now())"),
    "CREATE INDEX IF NOT EXISTS idx_audit_tenant_time ON audit_log (tenant_id, created_at DESC)",
    ("CREATE TABLE IF NOT EXISTS retention_policies ("
     " id UUID PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id UUID NOT NULL,"
     " data_class TEXT NOT NULL, source_type TEXT, retention_days INTEGER NOT NULL,"
     " archive BOOLEAN NOT NULL DEFAULT false, updated_by UUID,"
     " created_at TIMESTAMPTZ NOT NULL DEFAULT now(),"
     " UNIQUE (tenant_id, data_class, source_type))"),
    # Phase 6: execution log for retention runs (scheduled + manual). Makes outcomes
    # visible/auditable and failures surfaceable in admin/health.
    ("CREATE TABLE IF NOT EXISTS retention_runs ("
     " id BIGSERIAL PRIMARY KEY,"
     " trigger TEXT NOT NULL,"          # 'scheduled' | 'manual'
     " status TEXT NOT NULL,"           # 'running' | 'ok' | 'failed' | 'skipped'
     " dry_run BOOLEAN NOT NULL DEFAULT false,"
     " total_candidates INTEGER NOT NULL DEFAULT 0,"
     " total_deleted INTEGER NOT NULL DEFAULT 0,"
     " detail JSONB NOT NULL DEFAULT '{}',"
     " error TEXT,"
     " started_at TIMESTAMPTZ NOT NULL DEFAULT now(),"
     " finished_at TIMESTAMPTZ)"),
    "CREATE INDEX IF NOT EXISTS idx_retention_runs_started ON retention_runs (started_at DESC)",
    # Phase 1 (delete/mute): soft-suppression of individual alerts/events. Lives in
    # Postgres so it survives the worker re-deriving ClickHouse detections each cycle.
    # 'deleted' = hidden from all normal views + counts (evidence preserved in CH);
    # 'muted'   = hidden from default views + active counts, shown via include_muted,
    #             optionally temporary (muted_until). One current state per item.
    ("CREATE TABLE IF NOT EXISTS item_suppressions ("
     " id BIGSERIAL PRIMARY KEY,"
     " tenant_id UUID NOT NULL,"
     " item_type TEXT NOT NULL CHECK (item_type IN ('alert','event')),"
     " item_id TEXT NOT NULL,"
     " action TEXT NOT NULL CHECK (action IN ('deleted','muted')),"
     " reason TEXT,"
     " muted_until TIMESTAMPTZ,"
     " created_by UUID,"
     " created_at TIMESTAMPTZ NOT NULL DEFAULT now(),"
     " UNIQUE (tenant_id, item_type, item_id))"),
    "CREATE INDEX IF NOT EXISTS idx_item_suppressions_lookup ON item_suppressions (tenant_id, item_type, action)",
    # Phase 2: report delivery log (scheduled + manual drops to object storage).
    ("CREATE TABLE IF NOT EXISTS report_deliveries ("
     " id BIGSERIAL PRIMARY KEY,"
     " tenant_id UUID,"
     " kind TEXT NOT NULL,"            # 'alerts' | 'events'
     " trigger TEXT NOT NULL,"         # 'manual' | 'scheduled'
     " status TEXT NOT NULL,"          # 'ok' | 'failed'
     " object_uri TEXT,"
     " row_count INTEGER,"
     " error TEXT,"
     " created_by UUID,"
     " created_at TIMESTAMPTZ NOT NULL DEFAULT now())"),
    "CREATE INDEX IF NOT EXISTS idx_report_deliveries_time ON report_deliveries (created_at DESC)",
    # Phase 5: failed-login throttle/lockout, keyed by (lowercased) email identifier.
    # Sliding-window counter; locked_until temporarily blocks further attempts.
    ("CREATE TABLE IF NOT EXISTS login_throttle ("
     " identifier TEXT PRIMARY KEY,"
     " fail_count INTEGER NOT NULL DEFAULT 0,"
     " window_start TIMESTAMPTZ NOT NULL DEFAULT now(),"
     " locked_until TIMESTAMPTZ,"
     " updated_at TIMESTAMPTZ NOT NULL DEFAULT now())"),
    # Phase 3: manual event promotion. A reversible soft flag on an event marking
    # it an "incident" / event of interest. NOT a new alert and NOT a case record.
    ("CREATE TABLE IF NOT EXISTS event_flags ("
     " id BIGSERIAL PRIMARY KEY,"
     " tenant_id UUID NOT NULL,"
     " event_uid TEXT NOT NULL,"
     " flag TEXT NOT NULL DEFAULT 'incident',"
     " note TEXT,"
     " created_by UUID,"
     " created_at TIMESTAMPTZ NOT NULL DEFAULT now(),"
     " UNIQUE (tenant_id, event_uid))"),
    "CREATE INDEX IF NOT EXISTS idx_event_flags_lookup ON event_flags (tenant_id, flag)",
]


def run() -> None:
    for stmt in _STMTS:
        try:
            with cursor() as cur:
                cur.execute(stmt)
        except Exception as exc:  # noqa: BLE001
            log.warning("api migration skipped: %s", exc)
