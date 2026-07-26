"""Environment-driven configuration.

Defaults match infra/env/.env.example and docker-compose.yml so the stack runs
locally with zero extra setup. Every value is overridable via env var.
"""
from __future__ import annotations

import os
from dataclasses import dataclass


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


@dataclass(frozen=True)
class PostgresConfig:
    host: str = _env("POSTGRES_HOST", "postgres")
    port: int = int(_env("POSTGRES_PORT", "5432"))
    db: str = _env("POSTGRES_DB", "ueba")
    user: str = _env("POSTGRES_USER", "ueba")
    password: str = _env("POSTGRES_PASSWORD", "ueba_dev_only")

    @property
    def dsn(self) -> str:
        return (
            f"host={self.host} port={self.port} dbname={self.db} "
            f"user={self.user} password={self.password}"
        )


@dataclass(frozen=True)
class ClickHouseConfig:
    host: str = _env("CLICKHOUSE_HOST", "clickhouse")
    port: int = int(_env("CLICKHOUSE_PORT", "8123"))
    db: str = _env("CLICKHOUSE_DB", "ueba")
    user: str = _env("CLICKHOUSE_USER", "ueba")
    password: str = _env("CLICKHOUSE_PASSWORD", "ueba_dev_only")


@dataclass(frozen=True)
class IngestConfig:
    postgres: PostgresConfig = PostgresConfig()
    clickhouse: ClickHouseConfig = ClickHouseConfig()
    internal_api_token: str = _env("INTERNAL_API_TOKEN", "dev-only-shared-secret")
    # A default dev tenant so file upload works out-of-the-box, exactly like the
    # current single-file tool where there is no tenant concept at all.
    default_tenant_id: str = _env("DEFAULT_TENANT_ID", "00000000-0000-0000-0000-000000000001")
    # Cap in-memory batch size when normalizing very large files.
    max_batch_rows: int = int(_env("INGEST_MAX_BATCH_ROWS", "5000"))


CONFIG = IngestConfig()
