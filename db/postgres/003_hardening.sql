-- =====================================================================
-- Production hardening additions: audit log + per-tenant retention overrides.
-- Idempotent / additive. Nothing here drops data.
-- =====================================================================

-- Audit trail for admin / state-changing actions (connector edits, rule changes,
-- alert dispositions, logins, API-key lifecycle). Append-only by convention.
CREATE TABLE IF NOT EXISTS audit_log (
    id             BIGSERIAL PRIMARY KEY,
    tenant_id      UUID REFERENCES tenants(id) ON DELETE CASCADE,
    actor_user_id  UUID,
    actor_email    TEXT,
    action         TEXT NOT NULL,   -- e.g. connector.create, rule.update, alert.disposition, auth.login
    target_type    TEXT,            -- connector | rule | alert | user | api_key | import
    target_id      TEXT,
    detail         JSONB NOT NULL DEFAULT '{}',
    ip_address     INET,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_audit_tenant_time ON audit_log (tenant_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_action ON audit_log (action);
CREATE INDEX IF NOT EXISTS idx_audit_target ON audit_log (target_type, target_id);

-- Per-tenant (optionally per-source-type) retention overrides on top of the
-- global ClickHouse TTL defaults (docs/database-design.md §6). A background job
-- reconciles these into ClickHouse partition TTLs / deletes; absence = defaults.
CREATE TABLE IF NOT EXISTS retention_policies (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    data_class      TEXT NOT NULL CHECK (data_class IN
                        ('raw_events', 'normalized_events', 'detections', 'correlation_edges')),
    source_type     TEXT,            -- NULL = applies to all sources
    retention_days  INTEGER NOT NULL CHECK (retention_days > 0),
    archive         BOOLEAN NOT NULL DEFAULT false,  -- if true, export to object storage before delete
    updated_by      UUID REFERENCES users(id),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, data_class, source_type)
);
CREATE INDEX IF NOT EXISTS idx_retention_tenant ON retention_policies (tenant_id);

-- Rate-limit / replay bookkeeping for webhook sources (replay-safe ingestion).
CREATE TABLE IF NOT EXISTS webhook_delivery_dedup (
    tenant_id       UUID NOT NULL,
    connector_id    UUID NOT NULL,
    delivery_id     TEXT NOT NULL,   -- client-supplied idempotency key / event id
    received_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (connector_id, delivery_id)
);
-- prune old rows periodically; the PK gives O(1) duplicate rejection.
