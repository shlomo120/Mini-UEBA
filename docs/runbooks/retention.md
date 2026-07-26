# Runbook — Data Retention Execution

Retention reconciliation enforces per-tenant/per-source retention overrides on top
of the global ClickHouse table TTLs, and prunes dead-letter and bookkeeping rows.
It is exposed as an admin-only endpoint and defaults to **dry-run** (counts only).

> Both **scheduled** and **manual** execution are supported. Manual/operator steps
> are below; scheduling is described under "Scheduled execution".

## What it does

`services.retention.reconcile()` walks three destructive branches:

| Branch | Store | Selection | Default window |
|---|---|---|---|
| Per-policy event delete | ClickHouse `ueba.<data_class>` | `retention_policies` rows (tenant + optional source_type), `<time_col> < now() - INTERVAL <days> DAY` | policy-driven |
| Dead-letter pruning | ClickHouse `ueba.ingest_errors` | `ingest_time < now() - 90 DAY` | 90 days |
| Bookkeeping pruning | Postgres `file_import_jobs` | `started_at < now() - 365 days` | 365 days |

`data_class` → time column map: `raw_events`→`ingest_time`, `normalized_events`→`event_time`,
`detections`→`first_seen`, `correlation_edges`→`created_at`. Policies with an unknown
`data_class`, a non-UUID tenant, `retention_days <= 0`, or a bad `source_type` are
**skipped** (fail-closed; never interpolated into DDL).

## Endpoint

```
POST /api/v1/admin/maintenance/retention          # dry-run (counts only, no deletes)
POST /api/v1/admin/maintenance/retention?apply=true   # DESTRUCTIVE — actually deletes
```

Admin role required. Response shape:

```json
{
  "dry_run": false,
  "total_candidates": 17,
  "total_deleted": 17,
  "actions": [
    {"data_class": "normalized_events", "tenant": "…", "source_type": "…",
     "retention_days": 1, "candidates": 10, "archive": false, "deleted": 10},
    {"data_class": "ingest_errors", "retention_days": 90, "candidates": 5, "deleted": 5},
    {"data_class": "file_import_jobs (postgres)", "retention_days": 365, "candidates": 2, "deleted": 2}
  ]
}
```

## Standard operating procedure

1. **Always dry-run first** and review per-branch candidate counts:
   ```bash
   curl -s -XPOST "$API/api/v1/admin/maintenance/retention" \
     -H "X-Internal-Token: $TOKEN" -H "X-Tenant-Id: $TENANT" -H "X-Role: admin" | jq
   ```
2. Confirm the candidate counts match what you expect (spot-check ages in ClickHouse
   before deleting anything large).
3. **Apply** once the dry-run looks correct:
   ```bash
   curl -s -XPOST "$API/api/v1/admin/maintenance/retention?apply=true" \
     -H "X-Internal-Token: $TOKEN" -H "X-Tenant-Id: $TENANT" -H "X-Role: admin" | jq
   ```
4. Verify `total_deleted` equals the dry-run's `total_candidates` (barring rows that
   aged in between).

## Scheduled execution

python-api runs an internal scheduler thread (Phase 6). No external cron needed.

Config (env, see `infra/env/.env.example`):

| Var | Default | Meaning |
|---|---|---|
| `RETENTION_SCHEDULE_ENABLED` | `1` | `0` disables the scheduler |
| `RETENTION_INTERVAL_HOURS` | `24` | interval between runs |
| `RETENTION_SCHEDULE_INTERVAL_SECONDS` | — | overrides the hours value (testing) |
| `RETENTION_SCHEDULE_DRY_RUN` | `0` | `1` = count only; `0` = delete |

Guarantees:
- **No overlap / no duplicate runs.** Each run grabs a Postgres session advisory
  lock (`pg_try_advisory_lock`). If another run (scheduled or manual, on any api
  replica) holds it, the tick records `skipped` and does nothing.
- **Every run is recorded** in `retention_runs` (`trigger`, `status`,
  `total_deleted`, `detail`, `error`, timings). Manual runs go through the same
  recorded/locked path.
- **Failures are visible** in the `retention_runs` log, in python-api logs
  (`api.scheduler` / `api.retention`), and on the platform-health page as the
  "retention scheduler" component (`down` with the error on failure).

Inspect recent runs:

```
GET /api/v1/admin/maintenance/retention/runs?limit=20   # admin
```
```sql
SELECT trigger, status, total_deleted, error, started_at, finished_at
  FROM retention_runs ORDER BY started_at DESC LIMIT 20;
```

## Auditability

Every `apply=true` run writes an `audit_log` row:

```sql
SELECT action, target_type, detail->>'total_deleted' AS deleted, actor_user_id, created_at
  FROM audit_log WHERE action = 'retention.apply' ORDER BY created_at DESC;
```

`detail` contains the full per-branch `actions` array. Dry-runs are read-only and are
**not** audited (nothing changed). The apply is also logged at INFO by `api.retention`.

## Notes / caveats

- ClickHouse deletes use `ALTER TABLE … DELETE` mutations. `deleted` reflects the
  candidate count measured immediately before the mutation is issued; the mutation
  itself is asynchronous but typically completes within seconds. Re-running the
  endpoint is safe and **idempotent** — a second apply finds 0 candidates.
- `archive=true` on a policy is **disabled**: archive-to-object-storage is not
  implemented, so rather than delete data an operator wanted preserved, such
  policies **retain** (do not delete) the matching rows and each run reports them
  as `retained` with a `note`. Only `archive=false` policies delete. Implement and
  validate real archiving before enabling `archive=true`.
- The dead-letter (90d) and bookkeeping (365d) windows are constants in
  `services/python-api/app/services/retention.py` (`_DEAD_LETTER_DAYS`,
  `_IMPORT_JOB_DAYS`), not policy-driven.

## Runtime validation performed (throwaway data)

Proven end-to-end against the live stack with isolated `ret_throwaway` markers:
dry-run counted 10/5/2 candidates; `apply=true` deleted exactly 10/5/2 (total 17);
real data totals were unchanged (118 events / 0 errors / 8 jobs) and recent throwaway
rows survived; a second apply returned 0/0 (idempotent); two `retention.apply` audit
rows were written.
