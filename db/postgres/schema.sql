-- =====================================================================
-- Mini UEBA — PostgreSQL schema (control plane / transactional metadata)
-- =====================================================================
-- Owns: tenants, auth, RBAC, connector/parser/rule config, saved views,
--       cases/incidents, alert workflow state, reports, job bookkeeping.
--
-- Does NOT own: raw or normalized events, detections, correlation edges,
-- rollups — those live in ClickHouse (db/clickhouse/schema.sql). Postgres
-- is never used as the long-term event warehouse; file_import_jobs stores
-- job bookkeeping only, never the parsed events themselves.
--
-- Cross-database references (e.g. alert_dispositions.detection_id) are
-- stored as plain TEXT and are NOT enforceable foreign keys, since they
-- point into ClickHouse. Referential integrity for those is maintained by
-- application code (python-api), not the database.
-- =====================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- ---------------------------------------------------------------------
-- 1. tenants
-- ---------------------------------------------------------------------
CREATE TABLE tenants (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name        TEXT NOT NULL,
    slug        TEXT NOT NULL UNIQUE,
    status      TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'suspended')),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------
-- 2. permissions — global capability catalog (not tenant-scoped)
-- ---------------------------------------------------------------------
CREATE TABLE permissions (
    id          SMALLSERIAL PRIMARY KEY,
    code        TEXT NOT NULL UNIQUE, -- e.g. 'alerts.view','alerts.disposition','cases.manage','admin.connectors'
    description TEXT NOT NULL
);

-- ---------------------------------------------------------------------
-- 3. roles / 4. role_permissions
-- ---------------------------------------------------------------------
CREATE TABLE roles (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id   UUID REFERENCES tenants(id) ON DELETE CASCADE, -- NULL = built-in system role, shared across tenants
    name        TEXT NOT NULL,                                  -- 'admin' | 'analyst' | 'viewer' | custom
    is_system   BOOLEAN NOT NULL DEFAULT false,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, name)
);

CREATE TABLE role_permissions (
    role_id       UUID NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
    permission_id SMALLINT NOT NULL REFERENCES permissions(id) ON DELETE CASCADE,
    PRIMARY KEY (role_id, permission_id)
);

-- ---------------------------------------------------------------------
-- 5. users
-- ---------------------------------------------------------------------
CREATE TABLE users (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id      UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    email          TEXT NOT NULL,
    password_hash  TEXT NOT NULL,
    display_name   TEXT,
    role_id        UUID NOT NULL REFERENCES roles(id),
    status         TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'disabled')),
    last_login_at  TIMESTAMPTZ,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, email)
);

CREATE INDEX idx_users_tenant ON users (tenant_id);
CREATE INDEX idx_users_role ON users (role_id);

-- ---------------------------------------------------------------------
-- 6. api_keys
-- ---------------------------------------------------------------------
CREATE TABLE api_keys (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id     UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    user_id       UUID REFERENCES users(id) ON DELETE SET NULL, -- NULL = service/connector key, not a human
    name          TEXT NOT NULL,
    key_prefix    TEXT NOT NULL,       -- shown in UI, e.g. 'ueba_live_ab12'
    key_hash      TEXT NOT NULL,       -- hash of the full key; the raw key is never stored
    scopes        TEXT[] NOT NULL DEFAULT '{}',
    last_used_at  TIMESTAMPTZ,
    expires_at    TIMESTAMPTZ,
    revoked_at    TIMESTAMPTZ,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (key_prefix)
);

CREATE INDEX idx_api_keys_tenant ON api_keys (tenant_id);
CREATE INDEX idx_api_keys_user ON api_keys (user_id);

-- ---------------------------------------------------------------------
-- 7. parser_profiles
-- ---------------------------------------------------------------------
CREATE TABLE parser_profiles (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       UUID REFERENCES tenants(id) ON DELETE CASCADE, -- NULL = built-in, shared across tenants
    source_type     TEXT NOT NULL CHECK (source_type IN ('file_upload', 'webhook', 'syslog', 'snmp', 'windows_wec', 'sysmon')),
    vendor          TEXT NOT NULL DEFAULT 'microsoft',
    product         TEXT,
    parser_name     TEXT NOT NULL,     -- 'evtx_xml' | 'clixml' | 'syslog_rfc5424' | 'snmp_trap_v2c' | 'webhook_generic_json'
    parser_version  TEXT NOT NULL DEFAULT '1.0.0',
    field_mapping   JSONB NOT NULL DEFAULT '{}', -- source field -> canonical field mapping rules
    is_active       BOOLEAN NOT NULL DEFAULT true,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, source_type, parser_name, parser_version)
);

CREATE INDEX idx_parser_profiles_tenant_type ON parser_profiles (tenant_id, source_type);

-- ---------------------------------------------------------------------
-- 8. source_systems (connectors)
-- ---------------------------------------------------------------------
CREATE TABLE source_systems (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id          UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    source_type        TEXT NOT NULL CHECK (source_type IN ('file_upload', 'webhook', 'syslog', 'snmp', 'windows_wec', 'sysmon')),
    name               TEXT NOT NULL,
    vendor             TEXT,
    product             TEXT,
    config             JSONB NOT NULL DEFAULT '{}', -- bind address/port, webhook path, WEC subscription name, etc. (non-secret)
    parser_profile_id  UUID REFERENCES parser_profiles(id),
    enabled            BOOLEAN NOT NULL DEFAULT true,
    created_by         UUID REFERENCES users(id),
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, name)
);

CREATE INDEX idx_source_systems_tenant ON source_systems (tenant_id);
CREATE INDEX idx_source_systems_tenant_type ON source_systems (tenant_id, source_type);

-- ---------------------------------------------------------------------
-- 9. connector_credentials — metadata only; secrets live in an external vault/KMS
-- ---------------------------------------------------------------------
CREATE TABLE connector_credentials (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_system_id  UUID NOT NULL REFERENCES source_systems(id) ON DELETE CASCADE,
    credential_type   TEXT NOT NULL CHECK (credential_type IN ('shared_secret', 'snmp_community', 'api_token', 'basic_auth', 'client_cert')),
    secret_ref        TEXT NOT NULL, -- pointer into external secret store (Vault/KMS path) — never the raw secret
    metadata          JSONB NOT NULL DEFAULT '{}', -- non-secret metadata: cert expiry, key id, rotation policy
    rotated_at        TIMESTAMPTZ,
    expires_at        TIMESTAMPTZ,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_connector_credentials_source ON connector_credentials (source_system_id);

-- ---------------------------------------------------------------------
-- 10. rule_definitions — the built-in/custom rule catalog (A1, A2, ... R1)
-- ---------------------------------------------------------------------
CREATE TABLE rule_definitions (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id        UUID REFERENCES tenants(id) ON DELETE CASCADE, -- NULL = built-in, shared across tenants
    rule_code        TEXT NOT NULL, -- 'A1'..'A5','P1'..'P4','L1'..'L2','X1'..'X3','R1'
    name             TEXT NOT NULL,
    description      TEXT,
    category         TEXT, -- 'Authentication' | 'Privilege Escalation' | 'Lateral Movement' | 'Tamper' | 'Recon'
    logic_type       TEXT NOT NULL CHECK (logic_type IN ('threshold_window', 'sequence', 'single_event', 'multi_host')),
    default_severity TEXT NOT NULL CHECK (default_severity IN ('Low', 'Medium', 'High', 'Critical')),
    default_config   JSONB NOT NULL DEFAULT '{}', -- {"threshold":5,"window_minutes":10}
    is_builtin       BOOLEAN NOT NULL DEFAULT true,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, rule_code)
);

CREATE INDEX idx_rule_definitions_tenant ON rule_definitions (tenant_id);

-- ---------------------------------------------------------------------
-- 11. rule_configurations — per-tenant override of a rule_definition (Settings view)
-- ---------------------------------------------------------------------
CREATE TABLE rule_configurations (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id           UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    rule_definition_id  UUID NOT NULL REFERENCES rule_definitions(id) ON DELETE CASCADE,
    enabled             BOOLEAN NOT NULL DEFAULT true,
    threshold           INTEGER,
    window_minutes      INTEGER,
    severity_override   TEXT CHECK (severity_override IN ('Low', 'Medium', 'High', 'Critical')),
    extra_config        JSONB NOT NULL DEFAULT '{}', -- e.g. off-hours start/end, tz offset for A2
    updated_by          UUID REFERENCES users(id),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, rule_definition_id)
);

CREATE INDEX idx_rule_configurations_tenant ON rule_configurations (tenant_id);

-- ---------------------------------------------------------------------
-- 12. saved_searches
-- ---------------------------------------------------------------------
CREATE TABLE saved_searches (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id   UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    user_id     UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    view        TEXT NOT NULL CHECK (view IN ('events', 'alerts')),
    name        TEXT NOT NULL,
    filters     JSONB NOT NULL DEFAULT '{}', -- severity, category, channel, time range, free text, pivots
    is_shared   BOOLEAN NOT NULL DEFAULT false, -- visible tenant-wide vs. owner-only
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_saved_searches_tenant_user ON saved_searches (tenant_id, user_id);

-- ---------------------------------------------------------------------
-- 13. user_preferences
-- ---------------------------------------------------------------------
CREATE TABLE user_preferences (
    user_id           UUID PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    theme             TEXT NOT NULL DEFAULT 'dark',
    default_view      TEXT NOT NULL DEFAULT 'dashboard',
    events_page_size  INTEGER NOT NULL DEFAULT 50,
    timezone          TEXT NOT NULL DEFAULT 'UTC',
    extra             JSONB NOT NULL DEFAULT '{}',
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------
-- 14. cases (incidents)
-- ---------------------------------------------------------------------
CREATE TABLE cases (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id    UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    title        TEXT NOT NULL,
    description  TEXT,
    status       TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'investigating', 'closed')),
    severity     TEXT CHECK (severity IN ('Low', 'Medium', 'High', 'Critical')),
    opened_by    UUID REFERENCES users(id),
    assigned_to  UUID REFERENCES users(id),
    tags         TEXT[] NOT NULL DEFAULT '{}',
    opened_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    closed_at    TIMESTAMPTZ
);

CREATE INDEX idx_cases_tenant_status ON cases (tenant_id, status);
CREATE INDEX idx_cases_assigned_to ON cases (assigned_to);

-- ---------------------------------------------------------------------
-- 15. alert_dispositions — workflow state for a ClickHouse detection
-- ---------------------------------------------------------------------
CREATE TABLE alert_dispositions (
    detection_id  TEXT PRIMARY KEY, -- matches ClickHouse ueba.detections.id (cross-DB reference, not FK-enforced)
    tenant_id     UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    disposition   TEXT NOT NULL DEFAULT 'open' CHECK (disposition IN ('open', 'acknowledged', 'investigating', 'true_positive', 'false_positive', 'closed')),
    assigned_to   UUID REFERENCES users(id),
    notes         TEXT,
    updated_by    UUID REFERENCES users(id),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_alert_dispositions_tenant ON alert_dispositions (tenant_id);
CREATE INDEX idx_alert_dispositions_tenant_disposition ON alert_dispositions (tenant_id, disposition);

-- ---------------------------------------------------------------------
-- 16. case_alerts — links cases to ClickHouse detections
-- ---------------------------------------------------------------------
CREATE TABLE case_alerts (
    case_id       UUID NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    detection_id  TEXT NOT NULL, -- matches ClickHouse ueba.detections.id
    added_by      UUID REFERENCES users(id),
    added_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (case_id, detection_id)
);

CREATE INDEX idx_case_alerts_detection ON case_alerts (detection_id); -- "which case is this alert in"

-- ---------------------------------------------------------------------
-- 17. case_notes
-- ---------------------------------------------------------------------
CREATE TABLE case_notes (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id     UUID NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    author_id   UUID REFERENCES users(id),
    note        TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_case_notes_case ON case_notes (case_id);

-- ---------------------------------------------------------------------
-- 18. report_definitions / report_runs
-- ---------------------------------------------------------------------
CREATE TABLE report_definitions (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id      UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name           TEXT NOT NULL,
    description    TEXT,
    report_type    TEXT NOT NULL CHECK (report_type IN ('alert_summary', 'entity_activity', 'compliance_export', 'custom')),
    parameters     JSONB NOT NULL DEFAULT '{}', -- time range, filters, included views
    schedule_cron  TEXT, -- NULL = on-demand only
    created_by     UUID REFERENCES users(id),
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_report_definitions_tenant ON report_definitions (tenant_id);

CREATE TABLE report_runs (
    id                     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    report_definition_id   UUID NOT NULL REFERENCES report_definitions(id) ON DELETE CASCADE,
    status                 TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'running', 'completed', 'failed')),
    started_at             TIMESTAMPTZ,
    finished_at            TIMESTAMPTZ,
    output_ref             TEXT, -- path/URL to generated artifact (PDF/CSV) in object storage
    error_message          TEXT,
    created_at             TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_report_runs_definition ON report_runs (report_definition_id);

-- ---------------------------------------------------------------------
-- 19. file_import_jobs — job bookkeeping only; events themselves go to ClickHouse
-- ---------------------------------------------------------------------
CREATE TABLE file_import_jobs (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id          UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    source_system_id   UUID REFERENCES source_systems(id), -- NULL if ad hoc upload not tied to a saved connector
    parser_profile_id  UUID REFERENCES parser_profiles(id),
    uploaded_by        UUID REFERENCES users(id),
    filename           TEXT NOT NULL,
    file_size_bytes    BIGINT,
    status             TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'parsing', 'completed', 'failed')),
    event_count        INTEGER,
    error_message      TEXT,
    started_at         TIMESTAMPTZ,
    finished_at        TIMESTAMPTZ,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_file_import_jobs_tenant_status ON file_import_jobs (tenant_id, status);

-- ---------------------------------------------------------------------
-- 20. source_health — current snapshot per connector (history lives in
--     ClickHouse ueba.source_ingest_metrics)
-- ---------------------------------------------------------------------
CREATE TABLE source_health (
    source_system_id      UUID PRIMARY KEY REFERENCES source_systems(id) ON DELETE CASCADE,
    status                 TEXT NOT NULL DEFAULT 'unknown' CHECK (status IN ('healthy', 'degraded', 'down', 'unknown')),
    last_event_at           TIMESTAMPTZ,
    last_heartbeat_at       TIMESTAMPTZ,
    events_last_hour        INTEGER NOT NULL DEFAULT 0,
    error_count_last_hour   INTEGER NOT NULL DEFAULT 0,
    last_error              TEXT,
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------
-- 21. dashboard_presets
-- ---------------------------------------------------------------------
CREATE TABLE dashboard_presets (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id   UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    user_id     UUID REFERENCES users(id) ON DELETE CASCADE, -- NULL = tenant-wide default preset
    name        TEXT NOT NULL,
    layout      JSONB NOT NULL DEFAULT '{}', -- widget list/order/config
    is_default  BOOLEAN NOT NULL DEFAULT false,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_dashboard_presets_tenant_user ON dashboard_presets (tenant_id, user_id);

-- ---------------------------------------------------------------------
-- Seed: built-in permissions, system roles, and the current tool's rule catalog
-- ---------------------------------------------------------------------
INSERT INTO permissions (code, description) VALUES
    ('alerts.view', 'View alerts and evidence'),
    ('alerts.disposition', 'Change alert disposition/assignment'),
    ('events.view', 'View raw/normalized events'),
    ('cases.manage', 'Create and manage cases/incidents'),
    ('admin.connectors', 'Manage source systems/connectors'),
    ('admin.rules', 'Manage detection rule configuration'),
    ('admin.users', 'Manage tenant users and roles');

-- Built-in rule catalog, ported 1:1 from the current tool's getDefaultSettings().
INSERT INTO rule_definitions (tenant_id, rule_code, name, category, logic_type, default_severity, default_config, is_builtin) VALUES
    (NULL, 'A1', 'Brute Force Detected',        'Authentication',        'threshold_window', 'Critical', '{"threshold":5,"window_minutes":10}', true),
    (NULL, 'A2', 'Off-Hours Logon',             'Authentication',        'single_event',      'Medium',   '{"off_hours_start":20,"off_hours_end":8}', true),
    (NULL, 'A3', 'Impossible Travel',           'Authentication',        'threshold_window', 'Critical', '{"threshold":2,"window_minutes":5}', true),
    (NULL, 'A4', 'Pass-the-Hash Indicator',     'Authentication',        'single_event',      'Critical', '{}', true),
    (NULL, 'A5', 'Account Lockout',             'Authentication',        'single_event',      'High',     '{}', true),
    (NULL, 'P1', 'Privilege Escalation',        'Privilege Escalation',  'sequence',          'Critical', '{"window_seconds":30}', true),
    (NULL, 'P2', 'New Admin Account',           'Privilege Escalation',  'single_event',      'High',     '{}', true),
    (NULL, 'P3', 'Account Created',             'Privilege Escalation',  'single_event',      'Medium',   '{}', true),
    (NULL, 'P4', 'Password Reset',              'Privilege Escalation',  'single_event',      'Medium',   '{}', true),
    (NULL, 'L1', 'Lateral Movement',            'Lateral Movement',      'multi_host',        'High',     '{"threshold":3,"window_minutes":15}', true),
    (NULL, 'L2', 'SMB Logon Spike',             'Lateral Movement',      'threshold_window',  'High',     '{"threshold":3,"window_minutes":5}', true),
    (NULL, 'X1', 'Scheduled Task Created',      'Tamper',                'single_event',      'Medium',   '{}', true),
    (NULL, 'X2', 'Service Installed',           'Tamper',                'single_event',      'High',     '{}', true),
    (NULL, 'X3', 'Audit Log Cleared',           'Tamper',                'single_event',      'Critical', '{}', true),
    (NULL, 'R1', 'Recon Spray',                 'Recon',                 'threshold_window',  'High',     '{"threshold":10,"window_minutes":30}', true);
