"""SNMP trap collector — live SNMPv2c UDP listener.

Binds SNMP_TRAP_BIND (default 0.0.0.0:1620), decodes each received SNMPv2c trap
from BER wire bytes (see ber.py), and forwards the decoded-trap JSON to
python-ingest (POST /api/v1/ingest/snmp), which normalizes it via the existing
snmp_trap_v2c parser. Dependency-light: stdlib socket + requests, no pysnmp.

Note: SNMPv1 and SNMPv2c traps are decoded; SNMPv3 is rejected safely with a
logged reason (it requires USM auth/priv, out of scope for this collector).

Run: python -m collectors.snmp
"""
from __future__ import annotations

import os
import socket
import time

import requests

from collectors.common import INGEST_URL, INTERNAL_TOKEN, start_heartbeat

from .ber import BerError, decode_trap


def _bind() -> tuple:
    raw = os.environ.get("SNMP_TRAP_BIND", "0.0.0.0:1620")
    host, _, port = raw.partition(":")
    return host or "0.0.0.0", int(port or "1620")


def main() -> None:
    host, port = _bind()
    stats = {"forwarded": 0, "flush_failures": 0, "last_event_epoch": None, "last_flush_ok": None}

    def stats_fn():
        return {"status": "degraded" if stats["last_flush_ok"] is False else "up",
                "forwarded": stats["forwarded"], "flush_failures": stats["flush_failures"],
                "last_event_epoch": stats["last_event_epoch"]}

    start_heartbeat("collector-snmp", mode="active", stats_fn=stats_fn)

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((host, port))
    print(f"[snmp] listening for SNMPv2c traps on {host}:{port}", flush=True)

    while True:
        data, addr = sock.recvfrom(65535)
        try:
            trap = decode_trap(data, peer_ip=addr[0])
        except BerError as exc:
            print(f"[snmp] undecodable trap from {addr[0]}: {exc}", flush=True)
            continue
        try:
            resp = requests.post(f"{INGEST_URL}/api/v1/ingest/snmp", json=trap,
                                 headers={"X-Internal-Token": INTERNAL_TOKEN}, timeout=10)
            resp.raise_for_status()
            stats["forwarded"] += 1
            stats["last_event_epoch"] = time.time()
            stats["last_flush_ok"] = True
        except Exception as exc:  # noqa: BLE001 — log and keep listening
            stats["flush_failures"] += 1
            stats["last_flush_ok"] = False
            print(f"[snmp] forward failed: {exc}", flush=True)


if __name__ == "__main__":
    main()
