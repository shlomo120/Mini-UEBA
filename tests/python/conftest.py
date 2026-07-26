"""Test setup: put the repo root on sys.path so `import services.*` works without
installing anything, and expose the sample-data directory as a fixture. These
tests are pure (no PostgreSQL/ClickHouse needed) — they exercise the parsers and
the normalization pipeline, which is where parity with the current tool lives.
"""
from __future__ import annotations

import pathlib
import sys

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


@pytest.fixture
def sample_dir() -> pathlib.Path:
    return REPO_ROOT / "sample-data"
