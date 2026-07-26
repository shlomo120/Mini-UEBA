# Mini UEBA

Mini UEBA is a small User & Entity Behavior Analytics platform for lab and MVP use. It ingests log events from multiple sources, normalizes them into a single canonical event model, runs detection rules to produce evidence-based alerts, and provides an investigation UI for analysts and admins. [file:16][file:13]

The system is built as a containerized multi-service stack with clear separation between the UI, internal API, ingestion pipeline, detection worker, and storage layers. [file:16][file:17]

## What It Does

- Ingests events from Syslog, SNMP v1/v2c, files, Webhooks, and a WEC seam. [file:16][file:13]
- Normalizes every source into one canonical event model. [file:16][file:13]
- Runs detection rules to generate alerts, evidence, and correlation links. [file:16][file:13]
- Supports investigation by user, host, IP, event, and alert. [file:16][file:13]
- Provides RBAC/ABAC, retention, audit, suppression, reports, and archive handling. [file:16][file:13]

## Architecture

Mini UEBA follows a BFF-style design: `php-web` is the public entry point for users, `python-api` is the internal API for querying and investigation, `python-ingest` owns intake and normalization, `detection-worker` runs rule evaluation in the background, `ClickHouse` stores the event-scale data, `PostgreSQL` stores control-plane data, and `MinIO` stores archives and reports. [file:16][file:13][file:17]

### Core Services

- `php-web` — UI, authentication/session handling, administration, and reports. [file:16][file:17]
- `python-api` — internal API for alerts, events, correlation, settings, reports, and admin actions. [file:16][file:13]
- `python-ingest` — ingestion, deduplication, dead-letter handling, and normalization. [file:16][file:17]
- `detection-worker` — background rule engine that produces detections and evidence. [file:16][file:13]
- `collectors` — protocol-specific collectors for Syslog, SNMP, and WEC. [file:16][file:17]
- `postgres` — control-plane store for users, roles, rules, cases, audit, retention, and heartbeats. [file:13]
- `clickhouse` — analytical store for raw/normalized events, detections, evidence, correlation, and rollups. [file:13]
- `minio` — object storage for archive and report delivery. [file:16][file:13]

## Data Flow

```mermaid
flowchart TB
    A[Log Sources]
    B[Collectors]
    C[python-ingest]
    D[ClickHouse]
    E[PostgreSQL]
    F[Dead-letter / ingest_errors]
    G[detection-worker]
    H[Alerts / Evidence / Correlation]
    I[python-api]
    J[php-web]
    K[Analyst]
    L[MinIO]

    A --> B --> C
    C --> D
    C --> E
    C --> F
    D --> G
    E --> G
    G --> H
    H --> I
    I --> J
    J --> K
    I --> L
```

## Data Layer

### PostgreSQL
PostgreSQL stores transactional and low-volume control-plane data: tenants, users, roles, permissions, source systems, parser profiles, rule configurations, cases, alert dispositions, audit log, retention policies, heartbeats, report jobs, and related workflow tables. [file:13]

### ClickHouse
ClickHouse stores event-scale data: raw events, normalized events, detections, detection evidence, correlation edges, rollups, source ingest metrics, and ingest errors. [file:13]

### MinIO
MinIO stores JSONL archives and CSV reports as object storage. [file:16][file:13]

## Security

The platform uses RBAC/ABAC with scopes by source type, host, CIDR, and connector, and it fails closed when access cannot be expressed safely. It also records audit events, applies login throttling, and uses real heartbeats for honest health reporting. [file:16][file:13]

## Local Development

Run the full stack with:

```bash
docker compose up --build
```

To include the optional WEC profile:

```bash
docker compose --profile wec up --build
```

The default compose stack includes `postgres`, `clickhouse`, `python-api`, `python-ingest`, `collector-syslog`, `collector-snmp`, `detection-worker`, and `php-web`. `collector-windows-wec` is defined but disabled by default because it needs a real Windows WEC environment. [file:16][file:17]

## Repository Layout

```text
UEBA/
├── frontend-php/
├── services/
│   ├── python-api/
│   ├── python-ingest/
│   ├── parsers/
│   ├── detection/
│   ├── collectors/
│   └── common/
├── contracts/
├── infra/
├── docs/
├── tests/
└── sample-data/
```

## Relationship To The Legacy Tool

The old single-file client-side tool in `index.html` remains the reference implementation for event catalog mapping, detection rules, correlation logic, and parser behavior. Any new service must match that tool’s output on the same sample fixtures before it is considered complete. [file:10][file:17]

## Status And Limitations

- The WEC live collector still depends on a real Windows environment. [file:16]
- SNMP v3 is safely rejected rather than supported. [file:16]
- Some casework capabilities exist as groundwork but are not fully surfaced in the UI yet. [file:13][file:16]

## Related Documents

- `docs/ARCHITECTURE_bilingual.md` — current architecture document. [file:16]
- `database-design.md` — database layer design. [file:13]
- `architecture.md` — original foundation architecture. [file:17]
- `README.md` in the repo root — legacy standalone reference tool. [file:10]

## License

Add the repository license here.
