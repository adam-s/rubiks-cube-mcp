import json

import pytest
from observe import debug as dbg


@pytest.fixture
def fresh(tmp_path, monkeypatch):
    """Isolate every test on its own data dir + force DEBUG on."""
    monkeypatch.setenv("RUBIKS_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(dbg, "DEBUG", True)
    return tmp_path


def _read_lines(p):
    with open(p, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def test_log_writes_jsonl_with_required_fields(fresh):
    dbg.log("dashboard.api", "GET /workspaces", {"workspace": "default"})
    lines = _read_lines(dbg.debug_path())
    assert len(lines) == 1
    line = lines[0]
    assert line["src"] == "py"
    assert line["loc"] == "dashboard.api"
    assert line["msg"] == "GET /workspaces"
    assert line["data"] == {"workspace": "default"}
    assert isinstance(line["ts_ns"], int) and line["ts_ns"] > 0


def test_log_callable_data_only_runs_when_debug_on(fresh, monkeypatch):
    calls = {"n": 0}

    def factory():
        calls["n"] += 1
        return {"computed": True}

    dbg.log("loc", "msg", factory)
    assert calls["n"] == 1
    monkeypatch.setattr(dbg, "DEBUG", False)
    dbg.log("loc", "msg", factory)
    assert calls["n"] == 1, "callable should not run when DEBUG is off"


def test_debug_off_writes_nothing(fresh, monkeypatch):
    monkeypatch.setattr(dbg, "DEBUG", False)
    dbg.log("x", "y", {"a": 1})
    dbg.log_err("x", "y", RuntimeError("boom"))
    assert not dbg.debug_path().exists()


def test_log_err_serializes_exception(fresh):
    try:
        raise ValueError("specific message")
    except ValueError as e:
        dbg.log_err("api", "request failed", e)
    lines = _read_lines(dbg.debug_path())
    assert len(lines) == 1
    assert lines[0]["level"] == "error"
    err = lines[0]["data"]["err"]
    assert err["type"] == "ValueError"
    assert any("specific message" in a for a in err["args"])
    assert any("specific message" in t for t in err["traceback"])


def test_oversize_data_truncates_keeps_envelope(fresh):
    big = {"blob": "x" * (10 * 1024)}  # 10 KiB blob, well over PIPE_BUF
    dbg.log("loc", "huge", big)
    lines = _read_lines(dbg.debug_path())
    assert len(lines) == 1
    assert lines[0]["loc"] == "loc"
    assert lines[0]["msg"] == "huge"
    assert "_truncated" in lines[0]["data"]


def test_serialize_failure_falls_back(fresh):
    """Non-JSON-serializable data must not crash the caller."""

    class Weird:
        def __repr__(self):
            return "<Weird>"

    dbg.log("loc", "msg", {"bad": Weird()})
    # The default=str fallback in json.dumps handles this cleanly.
    lines = _read_lines(dbg.debug_path())
    assert len(lines) == 1


def test_concurrent_appends_atomic(fresh):
    """O_APPEND + single write() must not interleave lines."""
    import threading

    barrier = threading.Barrier(4)

    def worker(name):
        barrier.wait()
        for i in range(50):
            dbg.log(f"thread.{name}", f"line {i}", {"i": i})

    ts = [threading.Thread(target=worker, args=(n,)) for n in ("a", "b", "c", "d")]
    for t in ts:
        t.start()
    for t in ts:
        t.join()

    lines = _read_lines(dbg.debug_path())
    assert len(lines) == 200
    # Every line must be a complete dict with the required envelope.
    for line in lines:
        assert {"ts_ns", "src", "loc", "msg"}.issubset(line)


def test_rotation_at_threshold(fresh, monkeypatch):
    """When debug.jsonl exceeds the cap, the next write rotates it aside."""
    monkeypatch.setattr(dbg, "_ROTATE_AT_BYTES", 256)
    for i in range(20):
        dbg.log("loc", "filler", {"i": i, "pad": "x" * 60})
    # The current file is small (post-rotation); the .bak preserves the rest.
    backups = list(fresh.glob("debug.jsonl.*.bak"))
    assert backups, f"expected a .bak after rotation, got {list(fresh.iterdir())}"
