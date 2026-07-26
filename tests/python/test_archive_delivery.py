"""Archive backend + report delivery + retention archive-then-delete (Phase 2).

Pure unit level: the object store and DB are monkeypatched. Runtime end-to-end
(MinIO put, archive-then-delete, fail-safe) is proven separately against the stack.
"""
from __future__ import annotations

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "services" / "python-api"))

from app.services import archive, delivery, retention  # noqa: E402


def test_archive_disabled_raises(monkeypatch):
    monkeypatch.setattr(archive, "BACKEND", "none")
    assert archive.enabled() is False
    with pytest.raises(RuntimeError):
        archive.put("k", b"x")


def test_archive_local_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(archive, "BACKEND", "local")
    monkeypatch.setattr(archive, "_LOCAL_DIR", str(tmp_path))
    uri = archive.put("reports/a.csv", b"hello", "text/csv")
    assert uri.startswith("file://")
    assert (tmp_path / "reports/a.csv").read_bytes() == b"hello"


def test_retention_archive_then_delete_failsafe(monkeypatch):
    # archive.put raises -> data must be RETAINED, not deleted.
    monkeypatch.setattr(retention, "ch_query", lambda sql, params=None: [{"x": 1}])
    deleted = {"called": False}

    class _C:
        def command(self, sql): deleted["called"] = True
    monkeypatch.setattr(retention, "get_client", lambda: _C())
    import app.services.archive as arch
    monkeypatch.setattr(arch, "enabled", lambda: True)
    monkeypatch.setattr(arch, "describe", lambda: "s3 test")
    monkeypatch.setattr(arch, "put", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    monkeypatch.setattr(retention, "_audit", lambda *a, **k: None)

    act = {}
    retention._archive_then_delete("normalized_events", "1=1", 5, "t", "t", None, False, act)
    assert act.get("retained") is True and act.get("deleted", 0) == 0
    assert "archive_failed" in act
    assert deleted["called"] is False  # never issued the DELETE


def test_delivery_disabled_records_failed(monkeypatch):
    monkeypatch.setattr(delivery.archive, "enabled", lambda: False)
    recs = []
    monkeypatch.setattr(delivery, "pg_query", lambda sql, params=None: [{"id": 1, "created_at": "now"}])
    monkeypatch.setattr(delivery, "pg_exec", lambda sql, params=None: None)
    res = delivery.deliver("t", "alerts", "manual", None)
    assert res["ok"] is False and "disabled" in res["error"]


def test_delivery_bad_kind():
    with pytest.raises(ValueError):
        delivery.deliver("t", "bogus")
