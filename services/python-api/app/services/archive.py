"""Object-storage archive backend (Phase 2).

A small put-only abstraction over three honest backends, selected by ARCHIVE_BACKEND:

  none  (default) — archiving is DISABLED. enabled() is False; callers must not
                    pretend data was archived (retention then RETAINS, never deletes).
  local           — writes to a mounted durable directory (ARCHIVE_LOCAL_DIR). Real,
                    inspectable object drops; a legitimate object-store equivalent.
  s3              — writes to S3 / MinIO (ARCHIVE_S3_*) via boto3.

put() returns a stable URI string on success and raises on failure, so callers can
implement fail-safe archive-then-delete (never delete if the archive write failed).
"""
from __future__ import annotations

import os
import pathlib
from datetime import datetime, timezone
from typing import Optional

BACKEND = os.environ.get("ARCHIVE_BACKEND", "none").lower()
_LOCAL_DIR = os.environ.get("ARCHIVE_LOCAL_DIR", "/archive")
_S3_ENDPOINT = os.environ.get("ARCHIVE_S3_ENDPOINT", "")
_S3_BUCKET = os.environ.get("ARCHIVE_S3_BUCKET", "ueba-archive")
_S3_KEY = os.environ.get("ARCHIVE_S3_ACCESS_KEY", "")
_S3_SECRET = os.environ.get("ARCHIVE_S3_SECRET_KEY", "")


def enabled() -> bool:
    return BACKEND in ("local", "s3")


def describe() -> str:
    if BACKEND == "s3":
        return f"s3 {_S3_ENDPOINT}/{_S3_BUCKET}"
    if BACKEND == "local":
        return f"local {_LOCAL_DIR}"
    return "disabled"


def _s3_client():
    import boto3  # lazy: only needed for the s3 backend
    from botocore.config import Config
    return boto3.client(
        "s3", endpoint_url=_S3_ENDPOINT or None,
        aws_access_key_id=_S3_KEY or None, aws_secret_access_key=_S3_SECRET or None,
        config=Config(signature_version="s3v4", retries={"max_attempts": 2}),
        region_name="us-east-1",
    )


def _ensure_bucket(client) -> None:
    try:
        client.head_bucket(Bucket=_S3_BUCKET)
    except Exception:  # noqa: BLE001 — create on first use
        client.create_bucket(Bucket=_S3_BUCKET)


def put(key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
    """Store bytes at `key`; return a URI. Raises if the backend is disabled or the
    write fails (so archive-then-delete stays fail-safe)."""
    if not enabled():
        raise RuntimeError("archive backend disabled (ARCHIVE_BACKEND=none)")
    if BACKEND == "s3":
        client = _s3_client()
        _ensure_bucket(client)
        client.put_object(Bucket=_S3_BUCKET, Key=key, Body=data, ContentType=content_type)
        return f"s3://{_S3_BUCKET}/{key}"
    # local
    path = pathlib.Path(_LOCAL_DIR) / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return f"file://{path}"


def key_for(prefix: str, name: str, ext: str) -> str:
    ts = datetime.now(timezone.utc).strftime("%Y/%m/%d/%H%M%S")
    return f"{prefix}/{ts}-{name}.{ext}"
