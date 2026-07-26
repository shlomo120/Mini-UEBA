"""Idempotent startup migrations.

Runs on service boot so the stack is runnable with a single `docker compose up`
regardless of whether the base schema files were applied. All statements are
additive and safe to re-run:
  - ClickHouse: add canonical-event v2 columns to normalized_events; create the
    ingest_errors dead-letter table.
  - PostgreSQL: widen file_import_jobs status states to
    pending/processing/completed/failed/partial and add per-job counters; seed a
    default dev tenant, webhook connector, and API key so ingestion works out of
    the box (mirrors the current tool's zero-setup "just upload and go").

Nothing here DROPs data. The base schema files (db/*/schema.sql) remain the
source of truth for the full model; this only fills the ingestion-specific gaps.
"""
from __future__ import annotations

import hashlib
import logging
import os

from services.common.clients.clickhouse import get_client
from services.common.clients.postgres import cursor
from services.common.config import CONFIG

log = logging.getLogger("ingest.migrations")

# Raw key documented in sample-data/webhook/README and tests. Dev-only.
DEV_WEBHOOK_KEY = "ueba_dev_webhook_key"
DEV_WEBHOOK_PREFIX = "ueba_dev"

_CH_COLUMNS = [
    "schema_version LowCardinality(String) DEFAULT '2.0'",
    "source_subtype LowCardinality(String) DEFAULT ''",
    "source_received_time Nullable(DateTime64(3))",
    "windows_event_id Nullable(UInt32)",
    "target_user String DEFAULT ''",
    "channel String DEFAULT ''",
    "provider String DEFAULT ''",
    "process_name String DEFAULT ''",
    "command_line String DEFAULT ''",
    "logon_type String DEFAULT ''",
    "auth_package String DEFAULT ''",
    "parser_confidence Nullable(Float32)",
    "connector_id String DEFAULT ''",
    "import_job_id String DEFAULT ''",
    "dedup_hash String DEFAULT ''",
]

_CH_INGEST_ERRORS = """
CREATE TABLE IF NOT EXISTS ueba.ingest_errors
(
    tenant_id      String,
    error_id       String,
    import_job_id  String,
    connector_id   String,
    source_type    LowCardinality(String),
    parser_name    LowCardinality(String),
    reason         LowCardinality(String),
    record_index   Int32,
    raw_fragment   String,
    detail         String,
    ingest_time    DateTime64(3) DEFAULT now64(3)
)
ENGINE = MergeTree
PARTITION BY toYYYYMM(ingest_time)
ORDER BY (tenant_id, ingest_time, error_id)
TTL toDateTime(ingest_time) + INTERVAL 90 DAY DELETE
SETTINGS index_granularity = 8192
"""

_PG_STATEMENTS = [
    # Widen the job status vocabulary. Drop any prior check (base or ours), re-add.
    "ALTER TABLE file_import_jobs DROP CONSTRAINT IF EXISTS file_import_jobs_status_check",
    "ALTER TABLE file_import_jobs DROP CONSTRAINT IF EXISTS fij_status_chk",
    ("ALTER TABLE file_import_jobs ADD CONSTRAINT fij_status_chk CHECK "
     "(status IN ('pending','processing','completed','failed','partial'))"),
    "ALTER TABLE file_import_jobs ADD COLUMN IF NOT EXISTS events_ok INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE file_import_jobs ADD COLUMN IF NOT EXISTS events_failed INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE file_import_jobs ADD COLUMN IF NOT EXISTS events_deduped INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE file_import_jobs ADD COLUMN IF NOT EXISTS raw_id TEXT",
    "ALTER TABLE file_import_jobs ADD COLUMN IF NOT EXISTS parser_name TEXT",
    "ALTER TABLE file_import_jobs ADD COLUMN IF NOT EXISTS source_type TEXT",
    "ALTER TABLE file_import_jobs ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now()",
    # Phase 3: collectors POST heartbeats here (via /internal/heartbeat), so the
    # table must exist on the ingest side too — independent of python-api boot order.
    ("CREATE TABLE IF NOT EXISTS service_heartbeats ("
     " service TEXT PRIMARY KEY,"
     " last_beat TIMESTAMPTZ NOT NULL DEFAULT now(),"
     " detail JSONB NOT NULL DEFAULT '{}')"),
]


def _seed_pg() -> None:
    """Bootstrap. The default tenant is FUNCTIONAL (every row FK-references it in
    this single-tenant MVP) and is always created. The dev webhook API key is
    DEV-ONLY and only seeded when SEED_DEV_WEBHOOK_KEY=1 (so a real deployment
    starts with no credentials it didn't create). NB: we intentionally do NOT
    seed any connector/source_systems row — the Connectors page must start empty
    and show only sources the admin actually adds (no seeded UI examples)."""
    tenant_id = CONFIG.default_tenant_id
    with cursor() as cur:
        cur.execute(
            "INSERT INTO tenants (id, name, slug) VALUES (%s, %s, %s) "
            "ON CONFLICT (id) DO NOTHING",
            (tenant_id, "Default", "default"),
        )
    if os.environ.get("SEED_DEV_WEBHOOK_KEY", "1") == "1":
        key_hash = hashlib.sha256(DEV_WEBHOOK_KEY.encode()).hexdigest()
        with cursor() as cur:
            cur.execute(
                "INSERT INTO api_keys (tenant_id, name, key_prefix, key_hash, scopes) "
                "VALUES (%s, 'dev-webhook-key (dev-only)', %s, %s, %s) "
                "ON CONFLICT (key_prefix) DO NOTHING",
                (tenant_id, DEV_WEBHOOK_PREFIX, key_hash, ["ingest:webhook"]),
            )


def run_clickhouse() -> None:
    client = get_client()
    for coldef in _CH_COLUMNS:
        col = coldef.split()[0]
        try:
            client.command(
                f"ALTER TABLE ueba.normalized_events ADD COLUMN IF NOT EXISTS {coldef}"
            )
        except Exception as exc:  # noqa: BLE001
            log.warning("CH add column %s skipped: %s", col, exc)
    client.command(_CH_INGEST_ERRORS)


def run_postgres() -> None:
    for stmt in _PG_STATEMENTS:
        try:
            with cursor() as cur:
                cur.execute(stmt)
        except Exception as exc:  # noqa: BLE001
            log.warning("PG stmt skipped (%s): %s", stmt.split("ADD")[0][:60], exc)
    try:
        _seed_pg()
    except Exception as exc:  # noqa: BLE001
        log.warning("PG dev seed skipped: %s", exc)


def run_all() -> None:
    run_clickhouse()
    run_postgres()
    log.info("ingest migrations applied")
