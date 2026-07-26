# python-api

The internal query/BFF API consumed only by `frontend-php`. Owns all ClickHouse
access and connector/workflow reads-writes in Postgres. Reuses
`services/detection` (engine + correlation) and `services/parsers` (connector
test events). Not public — reachable only from php-web on the internal network.

## Endpoints
Investigation: `/dashboard/summary`, `/events` (+ `/events/{uid}`), `/alerts`
(+ `/alerts/{id}`, `/alerts/{id}/disposition`), `/correlation`, `/entities`
(+ `/entities/{user}`).
Admin: `/connectors` (CRUD + `/enabled`, `/test-event`, `/sample/{type}`),
`/source-health`, `/imports`, `/settings/rules`.

## Design
- Sync handlers → threadpool (blocking DB), like python-ingest.
- Alerts/correlation are computed **live** by running the detection engine over
  recent normalized events — always consistent with current data (a materialized
  `detections` table is the later optimization).
- Structured filters only; no query language reaches the client.
- Startup applies idempotent connector migrations (`app/migrations.py`).

## Auth
Trusts `X-Internal-Token` + `X-Tenant-Id/X-User-Id/X-Role` from php-web (which
authenticates the user). See `app/deps.py`.

## Run
`docker compose up python-api` (port 8001), or
`uvicorn app.main:app --app-dir services/python-api` with the DBs reachable.
