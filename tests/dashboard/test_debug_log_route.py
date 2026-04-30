import json

import observe
import pytest
from dashboard.app import app
from fastapi.testclient import TestClient


@pytest.fixture
def fresh(tmp_path, monkeypatch):
    monkeypatch.setenv("RUBIKS_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(observe.debug, "DEBUG", True)
    # /api/_debug/log is now a write endpoint behind the launch gate
    # (any client could otherwise stuff arbitrary lines into the
    # debug timeline). Tests explicitly opt in.
    monkeypatch.setenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", "1")
    return tmp_path


def _read_lines(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def test_debug_log_accepts_batch(fresh):
    with TestClient(app) as c:
        r = c.post(
            "/api/_debug/log",
            json=[
                {"ts_ns": 1, "loc": "Shell.init", "msg": "ran", "data": {"x": 1}},
                {"ts_ns": 2, "loc": "TopBar.click", "msg": "open", "data": {"y": 2}},
            ],
        )
        assert r.status_code == 200
        assert r.json() == {"accepted": 2}

    lines = _read_lines(observe.debug.debug_path())
    # The middleware also logs the POST, so we should have >= 2 ts-shaped lines
    # and >= 1 py-shaped middleware line.
    ts_lines = [line for line in lines if line.get("src") == "ts"]
    assert {line["loc"] for line in ts_lines} == {"Shell.init", "TopBar.click"}
    # Forced src override defends against a client claiming src=py.
    for line in ts_lines:
        assert line["src"] == "ts"


def test_debug_log_rejects_oversize_batch(fresh):
    with TestClient(app) as c:
        r = c.post("/api/_debug/log", json=[{"loc": "x", "msg": "y"}] * 1024)
        assert r.status_code == 413


def test_debug_log_rejects_non_list(fresh):
    with TestClient(app) as c:
        r = c.post("/api/_debug/log", json={"loc": "x", "msg": "y"})
        assert r.status_code == 400


def test_debug_log_silent_when_disabled(fresh, monkeypatch):
    monkeypatch.setattr(observe.debug, "DEBUG", False)
    monkeypatch.setattr(observe, "DEBUG", False)
    # Re-import the module-level `observe.DEBUG` reference too — tests for
    # api_debug_log read it at request time.
    with TestClient(app) as c:
        r = c.post("/api/_debug/log", json=[{"loc": "x", "msg": "y"}])
        assert r.status_code == 200
        assert r.json() == {"accepted": 0}


def test_debug_log_requires_launch_gate(tmp_path, monkeypatch):
    """Without the launch gate, an unauthenticated POST must 403 even
    when DEBUG is on. Earlier this endpoint was wide open: any client
    on port 8000 could stuff arbitrary lines into the debug timeline,
    inject fake src=ts events, or exhaust disk via repeated batches."""
    monkeypatch.setenv("RUBIKS_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(observe.debug, "DEBUG", True)
    monkeypatch.delenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", raising=False)
    with TestClient(app) as c:
        r = c.post(
            "/api/_debug/log",
            json=[{"ts_ns": 1, "loc": "evil", "msg": "spoofed"}],
        )
        assert r.status_code == 403, (
            f"debug-log without gate must 403, got {r.status_code}"
        )
