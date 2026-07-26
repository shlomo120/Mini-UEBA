# Ingestion MVP

Real, runnable ingestion for the next-gen Mini UEBA. Every source converges on
one normalization path (parser registry → canonical event v2 → ClickHouse), and
every ingested event is traceable back to its raw input.

## Sources implemented
| Source | Entry | Auth | Parser | Status |
|---|---|---|---|---|
| File upload / import | `POST /api/v1/ingest/upload` | internal token | sniffed: `evtx_xml` / `clixml` / `generic_json` / `generic_csv` / syslog | ✅ first-class |
| Webhook / API JSON | `POST /api/v1/ingest/webhook` | API key | `webhook_generic_json` | ✅ |
| Syslog | collector (UDP/TCP 5514) → `POST /api/v1/ingest/syslog` | internal token | `syslog_rfc` (RFC5424 + RFC3164) | ✅ |
| Windows import | file upload (EVTX XML / CLIXML) | internal token | `evtx_xml` / `clixml` | ✅ |
| SNMP trap | `snmp_trap_v2c` parser + collector | — | scaffold (accepts pre-decoded JSON) | 🟡 scaffold |
| Windows WEC | collector | — | reuses `evtx_xml` | 🟡 scaffold (`wec` profile) |

## Data flow
```
raw payload ──> store_raw() ──> raw_events (ClickHouse, retained)
     │                              ▲ raw_id
     └─> parser.parse() ─> ParsedEvent / ParsedError
                              │            │
                    finalize()+dedup       └─> ingest_errors (dead-letter)
                              │
                    normalized_events (ClickHouse)
   file imports also: file_import_jobs (Postgres) pending→processing→completed|partial|failed
```

## Robustness guarantees
- **No silent loss** — every parsed record yields an event or a dead-letter row;
  `file_import_jobs` counts `events_ok` / `events_failed` / `events_deduped`.
- **Raw fidelity** — full payload kept in `raw_events`; a denormalized copy is on
  each event (`raw_event`) for instant UI drill-down.
- **Traceability** — `normalized_events.raw_id → raw_events`, plus `import_job_id`
  / `connector_id` back to Postgres.
- **Dedup without corruption** — exact duplicates within one payload are dropped;
  cross-import recurrence is never suppressed.
- **Reprocessable** — a failed/partial job retains its `raw_id`, so it can be
  reprocessed from stored raw without the original upload.

## Run it
```bash
docker compose up --build            # core stack incl. python-ingest + collectors
docker compose --profile wec up --build   # add the Windows/WEC scaffold
```
Then use the commands in `sample-data/webhook/README.md`. python-ingest is on
`localhost:8002`; it applies its idempotent migrations (canonical v2 columns,
`ingest_errors`, dev tenant/key seeds) on startup.

## Test
```bash
pip install -r services/python-ingest/requirements.txt pytest
pytest tests/python
```
Parser and pipeline logic is pure (no DB needed) — that is where parity with the
current tool is proven, against fixtures in `sample-data/`.

## Extending
Add a source: write a `BaseParser` subclass in `services/parsers/<name>.py`,
register it in `registry.build_default_registry()`. No pipeline change needed.
