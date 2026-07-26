# python-ingest

The single front door that turns raw source data into normalized canonical
events. File upload, webhook, and syslog all converge on the same parser
registry, ClickHouse writer, and Postgres job tracking here — one normalization
path to test and trust.

## Endpoints
- `POST /api/v1/ingest/upload` — multipart file import (internal-token auth,
  proxied by php-web). Auto-detects format; `?parser=` override honored.
- `GET  /api/v1/ingest/jobs/{id}` — import job status.
- `POST /api/v1/ingest/webhook` — JSON alert intake (API-key auth).
- `POST /api/v1/ingest/syslog` — batched lines from the syslog collector (internal-token auth).
- `GET  /health`, `GET /ready`.

## Layout (`app/`)
- `main.py` — FastAPI wiring; runs idempotent `migrations.py` on startup.
- `deps.py` — internal-token and webhook API-key auth.
- `pipeline.py` — `resolve_parser` → `normalize` (finalize + within-batch dedup)
  → `persist`.
- `writer.py` — ClickHouse writes: `raw_events`, `normalized_events`, `ingest_errors`.
- `jobs.py` — Postgres `file_import_jobs` state machine
  (pending/processing/completed/partial/failed).
- `receivers/file_import.py` — the day-one "upload a log and investigate" flow.
- `routers/` — HTTP surface.

## Traceability & robustness
Every normalized event carries `raw_id` (→ `raw_events`), `import_job_id`, and
`connector_id`. Parse failures go to the `ingest_errors` dead-letter table, never
dropped. Within-batch dedup collapses exact duplicates in a single payload but
never suppresses cross-import recurrence (that is investigative signal).

## Local dev
Runs via `docker compose up` (service `python-ingest`, port 8002). Pure parser
and pipeline logic is unit-tested without any DB: `pytest tests/python`.
