"""Shared collector helpers: batched HTTP forwarding to python-ingest.

Deliberately dependency-light (stdlib + requests). A collector buffers incoming
lines and flushes them as a batch either when the buffer fills or a short timer
elapses — keeping throughput up without a message bus (which the MVP does not
need). If a flush fails, the batch is retried on the next tick rather than
dropped, so bursts are not silently lost.
"""
from __future__ import annotations

import os
import threading
import time
from typing import Callable, Dict, List, Optional

import requests

INGEST_URL = os.environ.get("PYTHON_INGEST_URL", "http://python-ingest:8000")
INTERNAL_TOKEN = os.environ.get("INTERNAL_API_TOKEN", "dev-only-shared-secret")
FLUSH_INTERVAL = float(os.environ.get("COLLECTOR_FLUSH_INTERVAL", "2.0"))
FLUSH_MAX = int(os.environ.get("COLLECTOR_FLUSH_MAX", "500"))
COLLECTOR_VERSION = os.environ.get("COLLECTOR_VERSION", "mvp-1")
HEARTBEAT_INTERVAL = float(os.environ.get("COLLECTOR_HEARTBEAT_INTERVAL", "15.0"))


class BatchForwarder:
    def __init__(self, endpoint: str) -> None:
        self.endpoint = endpoint.lstrip("/")
        self._buf: List[str] = []
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        # liveness/quality metrics surfaced via heartbeats (Phase 3)
        self.forwarded = 0
        self.flush_failures = 0
        self.last_event_epoch: Optional[float] = None
        self.last_flush_ok: Optional[bool] = None

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._flush()

    def submit(self, line: str, peer_ip: str = "") -> None:
        with self._lock:
            self._buf.append(line if not peer_ip else f"{line}")
            self.forwarded += 1
            self.last_event_epoch = time.time()
        if len(self._buf) >= FLUSH_MAX:
            self._flush()

    def stats(self) -> Dict:
        """Snapshot for heartbeats. status is a self-assessment: 'degraded' if the
        most recent flush failed, else 'up'. platform-health decides up-vs-idle
        from last_event_epoch (no recent events => idle, not down)."""
        return {
            "status": "degraded" if self.last_flush_ok is False else "up",
            "forwarded": self.forwarded,
            "flush_failures": self.flush_failures,
            "last_event_epoch": self.last_event_epoch,
        }

    def _loop(self) -> None:
        while not self._stop.is_set():
            time.sleep(FLUSH_INTERVAL)
            self._flush()

    def _flush(self) -> None:
        with self._lock:
            if not self._buf:
                return
            batch = self._buf
            self._buf = []
        try:
            resp = requests.post(
                f"{INGEST_URL}/{self.endpoint}",
                json={"lines": batch},
                headers={"X-Internal-Token": INTERNAL_TOKEN},
                timeout=10,
            )
            resp.raise_for_status()
            self.last_flush_ok = True
        except Exception as exc:  # noqa: BLE001 — retry on next tick, don't drop
            with self._lock:
                self._buf = batch + self._buf
            self.flush_failures += 1
            self.last_flush_ok = False
            print(f"[collector] flush failed, will retry: {exc}", flush=True)


def start_heartbeat(service: str, *, mode: str = "active",
                    stats_fn: Optional[Callable[[], Dict]] = None) -> threading.Thread:
    """Spawn a daemon thread that POSTs a heartbeat to python-ingest every
    HEARTBEAT_INTERVAL seconds. python-ingest (which owns the DB) upserts it into
    service_heartbeats, so platform-health reads a REAL signal — not an inference.

    mode='scaffold' collectors (snmp/windows_wec today) honestly report status
    'idle': the process is alive but not collecting. They never report 'up'.
    """
    def _beat() -> None:
        while True:
            try:
                if mode == "scaffold":
                    detail = {"status": "idle", "mode": "scaffold",
                              "note": "process alive; live collection not implemented"}
                else:
                    detail = dict(stats_fn() if stats_fn else {"status": "up"})
                    detail["mode"] = "active"
                detail["version"] = COLLECTOR_VERSION
                requests.post(
                    f"{INGEST_URL}/internal/heartbeat",
                    json={"service": service, "detail": detail},
                    headers={"X-Internal-Token": INTERNAL_TOKEN},
                    timeout=10,
                )
            except Exception as exc:  # noqa: BLE001 — heartbeat must never crash the collector
                print(f"[collector] heartbeat failed: {exc}", flush=True)
            time.sleep(HEARTBEAT_INTERVAL)

    t = threading.Thread(target=_beat, daemon=True)
    t.start()
    return t
