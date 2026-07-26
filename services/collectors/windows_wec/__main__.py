"""Windows Event Forwarding (WEC) collector — SCAFFOLD (BLOCKED without a lab).

The Windows import MVP is served today by file upload of EVTX XML / CLIXML (see
the evtx_xml and clixml parsers). This process is the seam where a live WEC
subscription reader plugs in: it would pull forwarded events from a Windows Event
Collector and forward them as EVTX XML to python-ingest (source_type='windows_wec'),
reusing the exact same parser — no new normalization path.

BLOCKED — cannot be completed or validated in this environment. Live WEC needs
Windows-only infrastructure that does not exist here, unlike SNMP (whose traps we
can craft as UDP packets and validate end-to-end). Exact prerequisites to unblock:

  1. A Windows Event Collector host with WinRM/WS-Man and a WEF source-initiated
     subscription configured (Group Policy or `wecutil`), collecting into the
     ForwardedEvents channel.
  2. One or more Windows source hosts forwarding events to that collector.
  3. Network reachability + credentials (Kerberos or cert) from this collector
     process to the WEC host's WS-Man endpoint (5985/5986).

The ingest+normalize SEAM is COMPLETE and validated: python-ingest exposes
POST /api/v1/ingest/wec, which accepts EVTX XML (ForwardedEvents shape) and stores
it as source_type='windows_wec'. A WS-Man reader only has to forward EVTX XML to
that endpoint — no new normalization work.

Exact remaining (environment-BLOCKED) step: implement the WS-Man pull subscription
reader here (e.g. via pywinrm or the Windows Event Log API on a Windows runtime),
render each forwarded event as EVTX XML, and POST it to /api/v1/ingest/wec. This
needs the Windows/WEC prerequisites above and cannot run in this Linux-only stack.
Until then this collector stays a scaffold and honestly reports 'idle'/scaffold in
health (never 'up').

Enabled only via the compose `wec` profile. Run: python -m collectors.windows_wec
"""
from __future__ import annotations

import time

from collectors.common import start_heartbeat


def main() -> None:
    print("[windows_wec] scaffold collector started; live WEC subscription "
          "reading deferred. File-based Windows import is fully supported today.",
          flush=True)
    # Honest heartbeat: alive but not collecting → status 'idle' / mode 'scaffold'.
    start_heartbeat("collector-windows-wec", mode="scaffold")
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    main()
