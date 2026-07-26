-- =====================================================================
-- Connector management additions (Phase: source onboarding)
-- Idempotent / additive. Applied on python-api startup and mountable via
-- docker-entrypoint-initdb.d. Nothing here drops data.
-- =====================================================================

-- Per-connector display label, tags, rate limit, and a stored sample payload
-- (used by the admin "sample payload preview" and "test event" workflows).
ALTER TABLE source_systems ADD COLUMN IF NOT EXISTS label TEXT;
ALTER TABLE source_systems ADD COLUMN IF NOT EXISTS tags TEXT[] NOT NULL DEFAULT '{}';
ALTER TABLE source_systems ADD COLUMN IF NOT EXISTS rate_limit_per_min INTEGER;
ALTER TABLE source_systems ADD COLUMN IF NOT EXISTS sample_payload TEXT;
ALTER TABLE source_systems ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now();

-- Richer health snapshot: 24h volume, a noisy flag, and free-form detail.
ALTER TABLE source_health ADD COLUMN IF NOT EXISTS events_last_24h INTEGER NOT NULL DEFAULT 0;
ALTER TABLE source_health ADD COLUMN IF NOT EXISTS noisy BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE source_health ADD COLUMN IF NOT EXISTS health_detail JSONB NOT NULL DEFAULT '{}';

-- Widen health status vocabulary to include 'noisy' (a healthy-but-loud source).
ALTER TABLE source_health DROP CONSTRAINT IF EXISTS source_health_status_check;
ALTER TABLE source_health DROP CONSTRAINT IF EXISTS sh_status_chk;
ALTER TABLE source_health ADD CONSTRAINT sh_status_chk
    CHECK (status IN ('healthy', 'degraded', 'down', 'noisy', 'unknown'));

-- Seed built-in parser profiles so connector forms have something to assign.
INSERT INTO parser_profiles (tenant_id, source_type, vendor, product, parser_name, parser_version)
VALUES
    (NULL, 'file_upload',  'microsoft', 'windows_security',   'evtx_xml',            '1.1.0'),
    (NULL, 'file_upload',  'microsoft', 'windows_powershell', 'clixml',              '1.0.0'),
    (NULL, 'syslog',       'generic',   'syslog',             'syslog_rfc',          '1.0.0'),
    (NULL, 'snmp',         'generic',   'generic_snmp_trap',  'snmp_trap_v2c',       '1.0.0'),
    (NULL, 'webhook',      'generic',   'generic_webhook',    'webhook_generic_json','1.0.0'),
    (NULL, 'windows_wec',  'microsoft', 'windows_security',   'evtx_xml',            '1.1.0')
ON CONFLICT (tenant_id, source_type, parser_name, parser_version) DO NOTHING;
