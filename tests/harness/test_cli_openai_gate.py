"""CLI subprocess tests for the openai gate. NEVER hits the real API.

The openai path always aborts at the confirmation prompt before the provider
is constructed. Setting OPENAI_API_KEY=fake is safe — abort happens first.
"""

from __future__ import annotations

import os
import subprocess
import sys


def _env(extra: dict[str, str] | None = None, *, drop_key: bool = True) -> dict[str, str]:
    e = os.environ.copy()
    if drop_key:
        e.pop("OPENAI_API_KEY", None)
    if extra:
        e.update(extra)
    return e


def test_openai_missing_key_exits_2():
    proc = subprocess.run(
        [sys.executable, "-m", "harness", "--provider", "openai", "--runs", "1"],
        env=_env(),
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 2, (proc.stdout, proc.stderr)
    assert "OPENAI_API_KEY" in proc.stderr


def test_openai_no_confirmation_aborts():
    proc = subprocess.run(
        [sys.executable, "-m", "harness", "--provider", "openai", "--runs", "1"],
        env=_env({"OPENAI_API_KEY": "fake"}, drop_key=False),
        input="\n",
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 1, (proc.stdout, proc.stderr)
    combined = proc.stdout + proc.stderr
    assert "Aborted" in combined or "abort" in combined.lower()


def test_openai_explicit_no_aborts():
    proc = subprocess.run(
        [sys.executable, "-m", "harness", "--provider", "openai", "--runs", "1"],
        env=_env({"OPENAI_API_KEY": "fake"}, drop_key=False),
        input="n\n",
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 1


def test_fake_provider_still_works():
    proc = subprocess.run(
        [sys.executable, "-m", "harness", "--provider", "fake", "--runs", "1", "--seed", "42"],
        env=_env(),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert "status=solved" in proc.stdout
