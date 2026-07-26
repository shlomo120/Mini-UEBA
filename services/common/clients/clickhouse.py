"""ClickHouse access via clickhouse-connect (HTTP).

The only path that writes event-scale data. Kept as a module-level singleton
client; clickhouse-connect clients are thread-safe for inserts/queries.
"""
from __future__ import annotations

from typing import Optional

import clickhouse_connect
from clickhouse_connect.driver.client import Client

from ..config import CONFIG

_client: Optional[Client] = None


def get_client() -> Client:
    global _client
    if _client is None:
        _client = clickhouse_connect.get_client(
            host=CONFIG.clickhouse.host,
            port=CONFIG.clickhouse.port,
            username=CONFIG.clickhouse.user,
            password=CONFIG.clickhouse.password,
            database=CONFIG.clickhouse.db,
        )
    return _client


def close_client() -> None:
    global _client
    if _client is not None:
        _client.close()
        _client = None
