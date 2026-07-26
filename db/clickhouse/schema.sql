-- =====================================================================
-- Mini UEBA — ClickHouse schema (event-scale data plane)
-- =====================================================================
-- Owns: raw events, normalized events, detections, evidence, correlation
-- edges, and pre-aggregated rollups for the Dashboard/Users views.
-- Accessed exclusively by python-api / detection workers — frontend-php
-- never connects here directly. See architecture.md §1 and §7.
-- =====================================================================

CREATE DATABASE IF NOT EXISTS ueba;

-- ---------------------------------------------------------------------
-- 1. raw_events — durable archive of everything received, pre-parse.
--    Short retention: bulky, mainly useful for re-parsing/debugging and
--    a short compliance window. See docs/database-design.md §6.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ueba.raw_events
(
    tenant_id           String,
    raw_id              String,
    source_system_id    String,                 -- references Postgres source_systems.id
    source_type         LowCardinality(String), -- file_upload | webhook | syslog | snmp | windows_wec | sysmon
    payload_format      LowCardinality(String), -- xml | clixml | syslog_rfc3164 | syslog_rfc5424 | snmp_trap | json
    ingest_time         DateTime64(3),
    received_at         DateTime64(3) DEFAULT now64(3),
    file_import_job_id  Nullable(String),       -- references Postgres file_import_jobs.id, when applicable
    payload             String CODEC(ZSTD(3))   -- original raw bytes/text, uncompressed logically
)
ENGINE = MergeTree
PARTITION BY toYYYYMM(ingest_time)
ORDER BY (tenant_id, ingest_time, raw_id)
TTL toDateTime(ingest_time) + INTERVAL 90 DAY DELETE
SETTINGS index_granularity = 8192;

-- ---------------------------------------------------------------------
-- 2. normalized_events — the canonical event model. Backs the Events
--    view timeline, the Users/entity view, and correlation lookups.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ueba.normalized_events
(
    tenant_id         String,
    event_uid         String,
    raw_id            Nullable(String),        -- link back to raw_events.raw_id when available
    source_type       LowCardinality(String),
    vendor            LowCardinality(String),
    product           LowCardinality(String),
    parser_name       LowCardinality(String),
    parser_version    LowCardinality(String),
    event_time        DateTime64(3),
    ingest_time       DateTime64(3),
    severity          LowCardinality(String),  -- info | low | medium | high | critical
    category          LowCardinality(String),  -- Authentication, Account Management, Process Execution, ...
    host              String,
    user              String,
    src_ip            String,
    dst_ip            String,
    event_id          String,                  -- source-native code, e.g. '4625' (not necessarily numeric)
    title             String,
    message            String,
    raw_event         String CODEC(ZSTD(3)),   -- denormalized raw payload for instant evidence expansion
    normalized_json   String CODEC(ZSTD(3)),   -- full normalized structure incl. source-specific fields
    entity_keys       Array(String),           -- e.g. ['user:jsmith','host:WIN10-042','ip:203.0.113.44']
    correlation_keys  Array(String),           -- pivot keys used by the correlation engine
    tags              Array(String),

    INDEX idx_host host TYPE bloom_filter GRANULARITY 4,
    INDEX idx_user user TYPE bloom_filter GRANULARITY 4,
    INDEX idx_src_ip src_ip TYPE bloom_filter GRANULARITY 4,
    INDEX idx_dst_ip dst_ip TYPE bloom_filter GRANULARITY 4,
    INDEX idx_event_id event_id TYPE bloom_filter GRANULARITY 4,
    INDEX idx_severity severity TYPE set(10) GRANULARITY 4,
    INDEX idx_category category TYPE set(64) GRANULARITY 4,
    INDEX idx_source_type source_type TYPE set(10) GRANULARITY 4,
    INDEX idx_entity_keys entity_keys TYPE bloom_filter GRANULARITY 4,
    INDEX idx_correlation_keys correlation_keys TYPE bloom_filter GRANULARITY 4
)
ENGINE = MergeTree
PARTITION BY toYYYYMM(event_time)
ORDER BY (tenant_id, event_time, event_uid)
TTL toDateTime(event_time) + INTERVAL 13 MONTH DELETE
SETTINGS index_granularity = 8192;

-- ---------------------------------------------------------------------
-- 3. detections — the Alerts view. ReplacingMergeTree lets a detection's
--    last_seen/event_count extend in place as more matching events arrive
--    within its window, while ORDER BY (tenant_id, id) keeps de-dup
--    correct (see docs/database-design.md §5 for the trade-off note).
--    A PROJECTION keeps a recency-sorted physical copy for the default
--    "most recent alerts" query the Alerts view always issues.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ueba.detections
(
    id                  String,
    tenant_id           String,
    rule_code           LowCardinality(String),
    rule_name           String,
    severity            LowCardinality(String), -- Low | Medium | High | Critical
    confidence          Float32,
    first_seen          DateTime64(3),
    last_seen           DateTime64(3),
    affected_user       String,
    affected_host       String,
    affected_ip         String,
    evidence_summary    String,
    recommended_action  String,
    matching_event_ids  Array(String),
    event_count         UInt32,

    INDEX idx_rule_code rule_code TYPE set(64) GRANULARITY 4,
    INDEX idx_severity severity TYPE set(10) GRANULARITY 4,
    INDEX idx_affected_user affected_user TYPE bloom_filter GRANULARITY 4,
    INDEX idx_affected_host affected_host TYPE bloom_filter GRANULARITY 4,
    INDEX idx_affected_ip affected_ip TYPE bloom_filter GRANULARITY 4,

    PROJECTION proj_by_recency
    (
        SELECT * ORDER BY (tenant_id, last_seen, severity)
    )
)
ENGINE = ReplacingMergeTree(last_seen)
PARTITION BY toYYYYMM(first_seen)
ORDER BY (tenant_id, id)
TTL toDateTime(first_seen) + INTERVAL 24 MONTH DELETE
SETTINGS index_granularity = 8192;

-- ---------------------------------------------------------------------
-- 4. detection_evidence — explicit evidence grouping: which events make
--    up a detection. Plus its reverse-lookup twin so clicking any event
--    in the Events view can show "part of Alert X" without a scan.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ueba.detection_evidence
(
    tenant_id     String,
    detection_id  String,
    event_uid     String,
    event_time    DateTime64(3),
    role          LowCardinality(String), -- anchor | supporting
    added_at      DateTime64(3) DEFAULT now64(3)
)
-- ReplacingMergeTree + event_uid in the sort key so the worker can re-scan a
-- window each cycle and re-insert evidence idempotently (duplicates collapse).
ENGINE = ReplacingMergeTree
PARTITION BY toYYYYMM(event_time)
ORDER BY (tenant_id, detection_id, event_uid)
TTL toDateTime(event_time) + INTERVAL 24 MONTH DELETE
SETTINGS index_granularity = 8192;

CREATE TABLE IF NOT EXISTS ueba.detection_evidence_by_event
(
    tenant_id     String,
    event_uid     String,
    detection_id  String,
    event_time    DateTime64(3),
    role          LowCardinality(String)
)
ENGINE = ReplacingMergeTree
PARTITION BY toYYYYMM(event_time)
ORDER BY (tenant_id, event_uid, detection_id)
TTL toDateTime(event_time) + INTERVAL 24 MONTH DELETE
SETTINGS index_granularity = 8192;

CREATE MATERIALIZED VIEW IF NOT EXISTS ueba.mv_detection_evidence_by_event
TO ueba.detection_evidence_by_event
AS SELECT tenant_id, event_uid, detection_id, event_time, role
FROM ueba.detection_evidence;

-- ---------------------------------------------------------------------
-- 5. correlation_edges — event-to-event links for investigation-chain
--    reconstruction. Ad-hoc pivots (the live correlation panel) query
--    normalized_events.entity_keys/correlation_keys directly; this table
--    stores confirmed/materialized relationships worth reusing (e.g.
--    chains behind a detection, or an analyst-pinned relationship).
--    Edges are inserted symmetrically (src->dst and dst->src as two
--    rows) so "all edges touching event X" is always a primary-key-
--    prefixed lookup regardless of which side X was on.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ueba.correlation_edges
(
    tenant_id                String,
    edge_id                  String,
    src_event_uid            String,
    dst_event_uid            String,
    relationship_type        LowCardinality(String), -- same_user | same_host | same_ip | same_session | sequence | rule_linked
    relationship_confidence  Float32,
    pivot_value              String,   -- the shared value tying the two events, e.g. '203.0.113.44' or 'jsmith'
    window_seconds           UInt32,
    src_event_time           DateTime64(3),
    created_at               DateTime64(3) DEFAULT now64(3),

    INDEX idx_pivot_value pivot_value TYPE bloom_filter GRANULARITY 4,
    INDEX idx_relationship_type relationship_type TYPE set(16) GRANULARITY 4
)
ENGINE = ReplacingMergeTree
PARTITION BY toYYYYMM(created_at)
ORDER BY (tenant_id, src_event_uid, relationship_type, dst_event_uid)
TTL toDateTime(created_at) + INTERVAL 13 MONTH DELETE
SETTINGS index_granularity = 8192;

-- ---------------------------------------------------------------------
-- 6. event_rollups_hourly / 7. event_rollups_daily — pre-aggregated
--    counts for the Dashboard, avoiding full scans of normalized_events.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ueba.event_rollups_hourly
(
    tenant_id     String,
    bucket_start  DateTime,
    source_type   LowCardinality(String),
    severity      LowCardinality(String),
    category      LowCardinality(String),
    event_count   AggregateFunction(sum, UInt64),
    unique_users  AggregateFunction(uniq, String),
    unique_hosts  AggregateFunction(uniq, String)
)
ENGINE = AggregatingMergeTree
PARTITION BY toYYYYMM(bucket_start)
ORDER BY (tenant_id, bucket_start, source_type, severity, category)
TTL bucket_start + INTERVAL 90 DAY DELETE
SETTINGS index_granularity = 8192;

CREATE MATERIALIZED VIEW IF NOT EXISTS ueba.mv_event_rollups_hourly
TO ueba.event_rollups_hourly
AS SELECT
    tenant_id,
    toStartOfHour(event_time) AS bucket_start,
    source_type,
    severity,
    category,
    sumState(toUInt64(1))     AS event_count,
    uniqState(user)           AS unique_users,
    uniqState(host)           AS unique_hosts
FROM ueba.normalized_events
GROUP BY tenant_id, bucket_start, source_type, severity, category;

CREATE TABLE IF NOT EXISTS ueba.event_rollups_daily
(
    tenant_id     String,
    bucket_start  Date,
    source_type   LowCardinality(String),
    severity      LowCardinality(String),
    category      LowCardinality(String),
    event_count   AggregateFunction(sum, UInt64),
    unique_users  AggregateFunction(uniq, String),
    unique_hosts  AggregateFunction(uniq, String)
)
ENGINE = AggregatingMergeTree
PARTITION BY toYYYYMM(bucket_start)
ORDER BY (tenant_id, bucket_start, source_type, severity, category)
TTL bucket_start + INTERVAL 3 YEAR DELETE
SETTINGS index_granularity = 8192;

CREATE MATERIALIZED VIEW IF NOT EXISTS ueba.mv_event_rollups_daily
TO ueba.event_rollups_daily
AS SELECT
    tenant_id,
    toDate(event_time)    AS bucket_start,
    source_type,
    severity,
    category,
    sumState(toUInt64(1)) AS event_count,
    uniqState(user)       AS unique_users,
    uniqState(host)       AS unique_hosts
FROM ueba.normalized_events
GROUP BY tenant_id, bucket_start, source_type, severity, category;

-- ---------------------------------------------------------------------
-- 8. top_entities_rollups — per-entity daily summary backing the Users
--    view's "most active/riskiest" lists without scanning raw events.
--    Populated by a nightly batch job (joins normalized_events with
--    detections at different grains), not a live materialized view —
--    simpler and cheap enough at this table's size.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ueba.top_entities_rollups
(
    tenant_id     String,
    bucket_start  Date,
    entity_type   LowCardinality(String), -- user | host | ip
    entity_value  String,
    event_count   UInt64,
    alert_count   UInt64,
    max_severity  LowCardinality(String),
    last_seen     DateTime64(3)
)
ENGINE = ReplacingMergeTree(last_seen)
PARTITION BY toYYYYMM(bucket_start)
ORDER BY (tenant_id, bucket_start, entity_type, entity_value)
TTL bucket_start + INTERVAL 2 YEAR DELETE
SETTINGS index_granularity = 8192;

-- ---------------------------------------------------------------------
-- 9. source_ingest_metrics — per-connector ingest volume/error time
--    series, backing the Admin panel's source-health charts (current
--    status snapshot lives in Postgres source_health).
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ueba.source_ingest_metrics
(
    tenant_id            String,
    source_system_id     String,
    bucket_start         DateTime,
    events_received      UInt64,
    events_parsed_ok     UInt64,
    events_parse_failed  UInt64,
    bytes_received       UInt64,
    avg_ingest_lag_ms    UInt32
)
ENGINE = SummingMergeTree((events_received, events_parsed_ok, events_parse_failed, bytes_received))
PARTITION BY toYYYYMM(bucket_start)
ORDER BY (tenant_id, source_system_id, bucket_start)
TTL bucket_start + INTERVAL 90 DAY DELETE
SETTINGS index_granularity = 8192;
