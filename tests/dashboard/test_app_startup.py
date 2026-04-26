"""Startup-side concerns: stale .tmp sweep + default workspace seed via lifespan."""

from __future__ import annotations

import os
import time

from dashboard.app import sweep_stale_tmp_files


def test_sweep_unlinks_stale_tmp_files(tmp_path):
    workspaces = tmp_path / "workspaces" / "alpha"
    workspaces.mkdir(parents=True)
    stale = workspaces / "workspace.json.tmp"
    stale.write_text("{}", encoding="utf-8")
    # Backdate the file by 60s to put it past the 10s threshold.
    old = time.time() - 60
    os.utime(stale, (old, old))

    fresh = workspaces / "1234.notes.json.tmp"
    fresh.write_text("{}", encoding="utf-8")  # mtime=now → preserved

    removed = sweep_stale_tmp_files(tmp_path / "workspaces")
    assert removed == 1
    assert not stale.exists()
    assert fresh.exists()


def test_sweep_handles_missing_root(tmp_path):
    assert sweep_stale_tmp_files(tmp_path / "does-not-exist") == 0
