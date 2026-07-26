# Source Connector Management & Onboarding

Production connector onboarding, management, health, and test-event workflows.
Operational configuration is kept **separate from the investigation experience**:
connectors/health/settings are admin-gated pages, distinct from the analyst flow.

## Model
`source_systems` (+ `002_connectors.sql` additions: `label`, `tags`,
`rate_limit_per_min`, `sample_payload`, `updated_at`) is the connector registry;
`connector_credentials` holds **secret references only** (never raw secrets —
those live in an external vault); `source_health` is the live health snapshot
(status, last_event_at, per-hour/24h volume, error counts, `noisy`). Parser
profiles (`parser_profiles`) are assignable per connector.

## Every connector supports
create · edit · enable/disable · tenant assignment · parser-profile assignment ·
source label + tags · health status · last seen · **test event** · **sample
payload preview** · auth secret/token metadata (where relevant). All from the
Connectors page (`/connectors`) and the connector form.

## Health at a glance
`services/health.py` classifies each source with simple, explainable rules
(no ML): **down** (a live source silent >60m), **degraded** (>20% parse
failures), **noisy** (healthy but very high volume), **healthy**, or **unknown**
(no data yet). The Source Health page buckets sources by status so "what's
broken?" is answerable in one glance; the Dashboard shows a compact roll-up.

## Test-event framework
`POST /api/v1/connectors/test-event` runs a payload through the **real parser
registry** and returns the normalized preview — **nothing is stored**. On the
connector form, the "Test event" box is pre-filled with a type-appropriate sample
so onboarding never starts blank; "Run test event" shows exactly how the source's
data will normalize (fields, severity, correlation keys) or the parse errors. This
is both the "sample payload preview" and the confidence check before enabling a
source.

## Onboarding flows

### Webhook
1. New connector → type **Webhook** → name it, set a rate limit, reference the
   endpoint secret.
2. Paste an example alert into Test event → confirm fields map (host/user/ip/
   severity). 3. Save & enable. 4. Sender POSTs to
   `/api/v1/ingest/webhook` with the API key. Replay-safe dedup + rate limiting
   are handled server-side.

### Syslog
1. New connector → **Syslog** → set bind/protocol in Config JSON
   (`{"bind":"0.0.0.0:5514","protocol":"udp"}`), add source tags, pick the syslog
   parser profile. 2. Test event with a sample line (RFC3164/5424) → confirm the
   message + structured data parse. 3. Save & enable → point devices at the
   collector (UDP/TCP 5514).

### Windows (staged)
- **Phase 1 (today):** create a **File import** / **Windows WEC** connector for
  metadata, then upload forwarded EVTX XML / CLIXML on **File imports** — the
  preserved day-one workflow (history, parse-results summary, error summary,
  reprocess from retained raw). Document your WEC-forward subscription in Config JSON.
- **Phase 2:** a direct collector plugs into the same normalization path (collector
  health surfaces on Source Health).

### SNMP trap
1. New connector → **SNMP** → reference the community/security secret, map OIDs in
   Config JSON (`{"oid_map":{...}}`). 2. Test event with a decoded trap JSON →
   confirm the rendered trap summary + inferred severity. 3. Save & enable.

### File import
Always available to analysts on **File imports**: drop EVTX XML / CLIXML / JSON /
CSV / syslog → a tracked job runs → import history shows status
(pending/processing/completed/partial/failed) with ok/failed/deduped counts and
error summary. Failed/partial jobs retain their raw payload for reprocessing.

### Future Sysmon
The Sysmon channel profile already normalizes forwarded Sysmon EVTX today; a
dedicated collector plugs in later without changing normalization.

## Keeping it practical
Per-type forms show only the few fields that matter (secret ref, rate limit,
binding hint) — arbitrary settings go in one Config JSON field, not a wall of
inputs. The goal an admin cares about — **is this source healthy, noisy, or
broken?** — is answered by a single badge everywhere a source appears.
