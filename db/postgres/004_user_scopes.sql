-- =====================================================================
-- Phase 3: fine-grained visibility scopes for UI users. Additive/idempotent.
-- =====================================================================
-- Model (simple scope-based RBAC/ABAC hybrid, not a policy engine):
--   role (admin | analyst | viewer) gives base capability;
--   user_scopes RESTRICT what an analyst/viewer can see. Semantics:
--     - role 'admin'                -> sees everything (bypass), manages users.
--     - non-admin WITH scope rows    -> sees only matching data (allow-list).
--     - non-admin WITHOUT scope rows -> unrestricted (backward compatible).
-- scope_type: source_type | host | cidr | connector
--   examples: ('source_type','syslog')  -> Syslog only
--             ('cidr','10.0.0.0/8')      -> only events with src_ip in range
--             ('host','WIN10-FIN-042')   -> only that host
--             ('connector',<uuid>)       -> only that connector's data

CREATE TABLE IF NOT EXISTS user_scopes (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id      UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    scope_type   TEXT NOT NULL CHECK (scope_type IN ('source_type', 'host', 'cidr', 'connector')),
    scope_value  TEXT NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, scope_type, scope_value)
);
CREATE INDEX IF NOT EXISTS idx_user_scopes_user ON user_scopes (user_id);
