"""Authentication outcomes (Phase 2/9) — unit level.

hash/verify are real (stdlib PBKDF2); the DB calls are monkeypatched so we can
assert each authenticate() branch: success, disabled, bad password, unknown user.
Also confirms a login audit row is attempted for every outcome.
"""
from __future__ import annotations

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "services" / "python-api"))

from app.services import auth  # noqa: E402


@pytest.fixture
def db(monkeypatch):
    state = {"row": None, "exec_calls": []}
    monkeypatch.setattr(auth, "pg_query", lambda sql, params=None: ([state["row"]] if state["row"] else []))
    monkeypatch.setattr(auth, "pg_exec", lambda sql, params=None: state["exec_calls"].append((sql, params)))
    # Isolate authenticate() from the Phase-5 throttle (its own tests cover it).
    monkeypatch.setattr(auth, "_lock_seconds", lambda ident: 0)
    monkeypatch.setattr(auth, "_register_failure", lambda ident: False)
    monkeypatch.setattr(auth, "_reset_throttle", lambda ident: None)
    return state


def _row(password="Secret123!", status="active", role="analyst"):
    return {"id": "u-1", "tenant_id": "t-1", "email": "a@b.c", "display_name": "A",
            "password_hash": auth.hash_password(password), "status": status, "role": role}


def test_password_roundtrip():
    h = auth.hash_password("hunter2")
    assert auth.verify_password("hunter2", h)
    assert not auth.verify_password("wrong", h)
    assert not auth.verify_password("x", "!disabled")


def test_authenticate_success(db):
    db["row"] = _row()
    res = auth.authenticate("a@b.c", "Secret123!")
    assert res and res["user_id"] == "u-1" and res["role"] == "analyst"
    assert any("login.success" in str(p) for _s, p in db["exec_calls"])


def test_authenticate_disabled(db):
    db["row"] = _row(status="disabled")
    assert auth.authenticate("a@b.c", "Secret123!") == {"error": "disabled"}
    assert any("login.disabled" in str(p) for _s, p in db["exec_calls"])


def test_authenticate_bad_password(db):
    db["row"] = _row()
    assert auth.authenticate("a@b.c", "WRONG") is None
    assert any("login.failed" in str(p) for _s, p in db["exec_calls"])


def test_authenticate_unknown_user(db):
    db["row"] = None
    assert auth.authenticate("nobody@x", "x") is None
    assert any("login.failed" in str(p) for _s, p in db["exec_calls"])
