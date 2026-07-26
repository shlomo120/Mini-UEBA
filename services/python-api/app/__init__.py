"""python-api — the internal query/BFF API consumed only by frontend-php.

Serves the investigation views (dashboard, events, alerts, correlation, users)
and the admin views (connectors, source health, imports, rule settings). Owns
all ClickHouse access and the connector/workflow reads-writes in Postgres.
Reuses services/detection (correlation + engine) and services/parsers (test
events). Not exposed publicly — reachable only from php-web on the internal net.
"""
