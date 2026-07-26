"""PostgreSQL access via a small psycopg3 connection pool.

Used for control-plane / job-tracking writes only (never event data). Handlers
in python-ingest are synchronous `def` functions, so FastAPI runs them in a
threadpool and this blocking pool is safe to use directly.
"""
from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator, Optional

from psycopg_pool import ConnectionPool

from ..config import CONFIG

_pool: Optional[ConnectionPool] = None


def get_pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        _pool = ConnectionPool(
            conninfo=CONFIG.postgres.dsn,
            min_size=1,
            max_size=int(__import__("os").environ.get("PG_POOL_MAX", "8")),
            open=True,
            kwargs={"autocommit": True},
        )
    return _pool


@contextmanager
def cursor() -> Iterator["psycopg.Cursor"]:  # noqa: F821
    with get_pool().connection() as conn:
        with conn.cursor() as cur:
            yield cur


def close_pool() -> None:
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None
