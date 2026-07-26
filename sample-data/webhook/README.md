# Sample payloads & how to send them

These files double as ingestion test fixtures and as copy-paste examples for
trying the running stack. The dev tenant, dev webhook connector, and dev API key
are seeded automatically on python-ingest startup (see
`services/python-ingest/app/migrations.py`).

**Dev webhook API key (local only):** `ueba_dev_webhook_key`

## File upload (proxied by php-web in production; direct for local testing)

```bash
curl -F "file=@sample-data/windows-events/failed-logons.xml" \
  -H "X-Internal-Token: dev-only-shared-secret" \
  http://localhost:8002/api/v1/ingest/upload
```

## Webhook JSON alert

```bash
curl -X POST http://localhost:8002/api/v1/ingest/webhook \
  -H "Authorization: Bearer ueba_dev_webhook_key" \
  -H "Content-Type: application/json" \
  --data @sample-data/webhook/alert.json
```

## Syslog (send a UDP line to the collector, which forwards to python-ingest)

```bash
logger -n localhost -P 5514 -d "<34>1 2026-07-21T22:14:15Z fw01 sshd 4821 ID47 - test from 203.0.113.44"
```

## Poll an import job

```bash
curl -H "X-Internal-Token: dev-only-shared-secret" \
  http://localhost:8002/api/v1/ingest/jobs/<job_id>
```
