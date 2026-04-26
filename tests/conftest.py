"""Shared fixtures: redirect data dir to a per-test tmp path."""

from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def isolated_data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    d = tmp_path / "rubiks-data"
    monkeypatch.setenv("RUBIKS_DATA_DIR", str(d))
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    return d
