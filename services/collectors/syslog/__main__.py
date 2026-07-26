"""Syslog collector — UDP + TCP listener that forwards lines to python-ingest.

Run: python -m collectors.syslog   (module path inside the collector image)
Binds SYSLOG_BIND (default 0.0.0.0:5514). Forwards to POST /api/v1/ingest/syslog
in batches. Does not parse — normalization happens once, in python-ingest.
"""
from __future__ import annotations

import os
import socket
import threading

from collectors.common import BatchForwarder, start_heartbeat


def _bind() -> tuple:
    raw = os.environ.get("SYSLOG_BIND", "0.0.0.0:5514")
    host, _, port = raw.partition(":")
    return host or "0.0.0.0", int(port or "5514")


def _udp_loop(host: str, port: int, fwd: BatchForwarder) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((host, port))
    print(f"[syslog] UDP listening on {host}:{port}", flush=True)
    while True:
        data, addr = sock.recvfrom(65535)
        for line in data.decode("utf-8", "replace").splitlines():
            if line.strip():
                fwd.submit(line, peer_ip=addr[0])


def _tcp_loop(host: str, port: int, fwd: BatchForwarder) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((host, port))
    sock.listen(50)
    print(f"[syslog] TCP listening on {host}:{port}", flush=True)
    while True:
        conn, addr = sock.accept()
        threading.Thread(target=_handle_tcp, args=(conn, addr, fwd), daemon=True).start()


def _handle_tcp(conn: socket.socket, addr, fwd: BatchForwarder) -> None:
    buf = b""
    with conn:
        while True:
            chunk = conn.recv(8192)
            if not chunk:
                break
            buf += chunk
            *lines, buf = buf.split(b"\n")
            for line in lines:
                s = line.decode("utf-8", "replace").strip()
                if s:
                    fwd.submit(s, peer_ip=addr[0])
        if buf.strip():
            fwd.submit(buf.decode("utf-8", "replace").strip(), peer_ip=addr[0])


def main() -> None:
    host, port = _bind()
    fwd = BatchForwarder("api/v1/ingest/syslog")
    fwd.start()
    # Real heartbeat: up while forwarding, degraded on flush errors; platform-health
    # derives idle when the beat is fresh but no events have arrived recently.
    start_heartbeat("collector-syslog", mode="active", stats_fn=fwd.stats)
    t_udp = threading.Thread(target=_udp_loop, args=(host, port, fwd), daemon=True)
    t_tcp = threading.Thread(target=_tcp_loop, args=(host, port, fwd), daemon=True)
    t_udp.start()
    t_tcp.start()
    t_udp.join()


if __name__ == "__main__":
    main()
