"""WebSocket round-trip tests for /ws/workspaces/{w}/sessions/{s}."""

from __future__ import annotations

import time

import observe
from dashboard.app import app
from fastapi.testclient import TestClient


def _drain_until(ws, predicate, timeout: float = 2.0) -> list[dict]:
    deadline = time.monotonic() + timeout
    out: list[dict] = []
    while time.monotonic() < deadline:
        msg = ws.receive_json()
        out.append(msg)
        if predicate(msg):
            return out
    raise AssertionError(f"predicate not satisfied within {timeout}s; got {out!r}")


def _seed_run(workspace: str, session_id: str | None = None) -> tuple[str, str]:
    sid = session_id or observe.start_session(workspace=workspace)
    run = observe.start_run(session_id=sid, workspace=workspace)
    run.log(
        "tool_call",
        tool="apply_moves",
        args={"moves": "R"},
        result_state="U" * 9 + "R" * 9 + "F" * 9 + "D" * 9 + "L" * 9 + "B" * 9,
        result={},
    )
    run.end(status="abandoned")
    return sid, run.run_id


def test_snapshot_then_live(isolated_data_dir):
    workspace = "default"
    sid, rid1 = _seed_run(workspace)

    c = TestClient(app)
    with c.websocket_connect(f"/ws/workspaces/{workspace}/sessions/{sid}") as ws:
        msgs = _drain_until(ws, lambda m: m["type"] == "snapshot_end", timeout=2.0)
        assert msgs[0]["type"] == "snapshot_start"
        assert msgs[-1]["type"] == "snapshot_end"
        events = [m for m in msgs if m["type"] == "event"]
        assert len(events) >= 3
        assert all(m["run_id"] == rid1 for m in events)
        snap_kinds = [m["event"].get("kind") for m in events]
        assert snap_kinds[0] == "run_start", snap_kinds
        assert snap_kinds[-1] == "run_end", snap_kinds
        # Snapshot events must be in monotone ts_ns order — if a snapshot
        # replay loop or unsorted reader leaks duplicates / out-of-order
        # events, the scrub UI's binary search over ts_ns goes off a cliff.
        ts = [m["event"].get("ts_ns") for m in events]
        assert all(t is not None for t in ts), ts
        assert ts == sorted(ts), ts
        # No exact duplicates (defends against snapshot replay loops).
        seen = set()
        for ev in events:
            key = (ev["run_id"], ev["event"].get("ts_ns"), ev["event"].get("kind"))
            assert key not in seen, f"duplicate snapshot event: {key}"
            seen.add(key)

        run2 = observe.start_run(session_id=sid, workspace=workspace)
        rid2 = run2.run_id
        run2.log("tool_call", tool="scramble", args={}, result={})
        run2.end(status="solved")

        live = _drain_until(
            ws,
            lambda m: m.get("type") == "run_end" and m.get("run_id") == rid2,
            timeout=3.0,
        )
        kinds = [(m["type"], m.get("run_id")) for m in live]
        assert ("run_start", rid2) in kinds
        live_events = [m for m in live if m["type"] == "event" and m["run_id"] == rid2]
        assert len(live_events) >= 3
        assert any(
            ev["event"].get("kind") == "tool_call" and ev["event"].get("tool") == "scramble"
            for ev in live_events
        )
        live_ts = [ev["event"].get("ts_ns") for ev in live_events]
        assert all(t is not None for t in live_ts), live_ts
        assert live_ts == sorted(live_ts), live_ts


def test_two_clients_both_receive(isolated_data_dir):
    workspace = "default"
    sid, _ = _seed_run(workspace)

    c = TestClient(app)
    with (
        c.websocket_connect(f"/ws/workspaces/{workspace}/sessions/{sid}") as ws1,
        c.websocket_connect(f"/ws/workspaces/{workspace}/sessions/{sid}") as ws2,
    ):
        for ws in (ws1, ws2):
            _drain_until(ws, lambda m: m["type"] == "snapshot_end", timeout=2.0)

        run2 = observe.start_run(session_id=sid, workspace=workspace)
        rid2 = run2.run_id
        run2.log("tool_call", tool="apply_moves", args={"moves": "U"}, result={})
        run2.end(status="abandoned")

        for ws in (ws1, ws2):
            live = _drain_until(
                ws,
                lambda m: m.get("type") == "run_end" and m.get("run_id") == rid2,
                timeout=3.0,
            )
            assert any(
                m["type"] == "event"
                and m["run_id"] == rid2
                and m["event"].get("kind") == "tool_call"
                for m in live
            )


def test_disconnect_cleans_up(isolated_data_dir, caplog):
    workspace = "default"
    sid, _ = _seed_run(workspace)

    c = TestClient(app)
    with c.websocket_connect(f"/ws/workspaces/{workspace}/sessions/{sid}") as ws:
        _drain_until(ws, lambda m: m["type"] == "snapshot_end", timeout=2.0)
    from dashboard.api import hub

    time.sleep(0.1)
    assert (workspace, sid) not in hub._subs

    run2 = observe.start_run(session_id=sid, workspace=workspace)
    run2.log("tool_call", tool="apply_moves", args={"moves": "F"}, result={})
    run2.end(status="abandoned")
    time.sleep(0.4)
    errors = [r for r in caplog.records if r.levelname == "ERROR"]
    assert errors == [], f"unexpected errors: {[r.getMessage() for r in errors]}"


def test_unknown_session_returns_empty_snapshot(isolated_data_dir):
    workspace = "default"
    sid = "1700000000-ghostsess"

    c = TestClient(app)
    with c.websocket_connect(f"/ws/workspaces/{workspace}/sessions/{sid}") as ws:
        msgs = _drain_until(ws, lambda m: m["type"] == "snapshot_end", timeout=2.0)
        assert msgs[0]["type"] == "snapshot_start"
        assert msgs[-1]["type"] == "snapshot_end"
        between = [m for m in msgs if m["type"] == "event"]
        assert between == []

        run = observe.start_run(session_id=sid, workspace=workspace)
        rid = run.run_id
        run.log("tool_call", tool="apply_moves", args={"moves": "L"}, result={})
        run.end(status="abandoned")

        live = _drain_until(
            ws,
            lambda m: m.get("type") == "run_end" and m.get("run_id") == rid,
            timeout=3.0,
        )
        assert any(m["type"] == "run_start" and m["run_id"] == rid for m in live)
        assert any(m["type"] == "event" and m["event"].get("kind") == "tool_call" for m in live)
