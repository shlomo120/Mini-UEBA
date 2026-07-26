# collectors

Protocol-specific listeners:
- `syslog/` — live UDP/TCP listener, forwards batches to `python-ingest`.
- `snmp/` — live SNMP **trap** receiver. Decodes **SNMPv1 and SNMPv2c** BER traps
  (stdlib, no pysnmp) → decoded-trap JSON → `POST /api/v1/ingest/snmp`. **SNMPv3 is
  rejected safely** (requires USM auth/priv). See `snmp/ber.py`.
- `windows-wec/` — Windows Event Forwarding reader. The **ingest seam is done**
  (`POST /api/v1/ingest/wec` accepts EVTX XML → `windows_wec` events); the **live
  WS-Man subscription reader is a scaffold** (env-blocked — needs a Windows/WEC host),
  opt-in via the `wec` compose profile. It heartbeats as `idle`/scaffold, never `up`.

Collectors are dependency-light (stdlib + `requests`), hold **no DB driver**, and forward over
**HTTP to `python-ingest`** (there is no queue/broker — Redis was removed; the platform is
poll-based). Each also POSTs a **heartbeat** to `python-ingest` (`/internal/heartbeat`) so
platform health reflects a real signal. Normalization stays centralized in `services/parsers` /
`python-ingest` so there is one code path to trust, not one per source.
