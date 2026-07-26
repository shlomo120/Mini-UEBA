"""Thin query helpers over the shared ClickHouse + Postgres clients.

ClickHouse queries use clickhouse-connect server-side parameters ({name:Type})
so nothing is string-interpolated into SQL. Postgres uses the psycopg pool.
"""
from __future__ import annotations

from typing import Dict, List, Optional

from services.common.clients.clickhouse import get_client
from services.common.clients.postgres import cursor


def ch_query(sql: str, params: Optional[Dict] = None) -> List[Dict]:
    result = get_client().query(sql, parameters=params or {})
    cols = result.column_names
    return [dict(zip(cols, row)) for row in result.result_rows]


def pg_query(sql: str, params: tuple = ()) -> List[Dict]:
    with cursor() as cur:
        cur.execute(sql, params)
        if cur.description is None:
            return []
        cols = [c.name for c in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]


def pg_exec(sql: str, params: tuple = ()) -> None:
    with cursor() as cur:
        cur.execute(sql, params)
