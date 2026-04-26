"""WebSocket round-trip tests for /ws/projects/{p}/sessions/{s}.

Uses FastAPI's TestClient WebSocket support (sync), so we don't need anyio
markers in these tests — TestClient runs the app on its own event loop.
We poll for messages with a deadline rather than awaiting; this keeps tests
deterministic without depending on asyncio internals.
"""

from __future__ import annotations

import time

import observe
from dashboard.app import app
from fastapi.testclient import TestClient


def _drain_until(ws, predicate, timeout: float = 2.0) -> list[dict]:
    """Receive messages until predicate(msg) is True or timeout. Returns all
    messages received including the terminator."""
    deadline = time.monotonic() + timeout
    out: list[dict] = []
    while time.monotonic() < deadline:
        # TestClient WS receive_json blocks until a message arrives. To avoid
        # hanging past the deadline, we rely on the fact that each test
        # appends within a known short window.
        msg = ws.receive_json()
        out.append(msg)
        if predicate(msg):
            return out
    raise AssertionError(f"predicate not satisfied within {timeout}s; got {out!r}")


def _seed_run(project: str, session_id: str | None = None) -> tuple[str, str]:
    """Create one full run on disk; returns (session_id, run_id)."""
    sid = session_id or observe.start_session(project=project)
    run = observe.start_run(session_id=sid, project=project)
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
    project = "default"
    sid, rid1 = _seed_run(project)

    c = TestClient(app)
    with c.websocket_connect(f"/ws/projects/{project}/sessions/{sid}") as ws:
        # Snapshot phase
        msgs = _drain_until(ws, lambda m: m["type"] == "snapshot_end", timeout=2.0)
        assert msgs[0]["type"] == "snapshot_start"
        assert msgs[-1]["type"] == "snapshot_end"
        events = [m for m in msgs if m["type"] == "event"]
        assert len(events) >= 3  # run_start + tool_call + run_end
        assert all(m["run_id"] == rid1 for m in events)

        # Live phase: append a fresh run while WS is open.
        run2 = observe.start_run(session_id=sid, project=project)
        rid2 = run2.run_id
        run2.log("tool_call", tool="scramble", args={}, result={})
        run2.end(status="solved")

        # Within a couple of poll cycles we should see a run_start + 3 events
        # + run_end announce. Drain until we see the announced run_end.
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


def test_two_clients_both_receive(isolated_data_dir):
    project = "default"
    sid, _ = _seed_run(project)

    c = TestClient(app)
    with (
        c.websocket_connect(f"/ws/projects/{project}/sessions/{sid}") as ws1,
        c.websocket_connect(f"/ws/projects/{project}/sessions/{sid}") as ws2,
    ):
        for ws in (ws1, ws2):
            _drain_until(ws, lambda m: m["type"] == "snapshot_end", timeout=2.0)

        run2 = observe.start_run(session_id=sid, project=project)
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
    project = "default"
    sid, _ = _seed_run(project)

    c = TestClient(app)
    with c.websocket_connect(f"/ws/projects/{project}/sessions/{sid}") as ws:
        _drain_until(ws, lambda m: m["type"] == "snapshot_end", timeout=2.0)
    # WS now closed. Confirm hub forgot the subscription.
    from dashboard.api import hub

    # Give the server's finally-block a moment to run.
    time.sleep(0.1)
    assert (project, sid) not in hub._subs

    # Append more events after disconnect; nothing should crash.
    run2 = observe.start_run(session_id=sid, project=project)
    run2.log("tool_call", tool="apply_moves", args={"moves": "F"}, result={})
    run2.end(status="abandoned")
    # Wait one poll interval just to be safe.
    time.sleep(0.4)
    # No exceptions logged from the watcher (it should be cancelled).
    errors = [r for r in caplog.records if r.levelname == "ERROR"]
    assert errors == [], f"unexpected errors: {[r.getMessage() for r in errors]}"


def test_unknown_session_returns_empty_snapshot(isolated_data_dir):
    project = "default"
    sid = "1700000000-ghostsess"  # never created

    c = TestClient(app)
    with c.websocket_connect(f"/ws/projects/{project}/sessions/{sid}") as ws:
        msgs = _drain_until(ws, lambda m: m["type"] == "snapshot_end", timeout=2.0)
        assert msgs[0]["type"] == "snapshot_start"
        assert msgs[-1]["type"] == "snapshot_end"
        # No events between snapshot_start and snapshot_end.
        between = [m for m in msgs if m["type"] == "event"]
        assert between == []

        # Now create the session + a run; live events should arrive.
        run = observe.start_run(session_id=sid, project=project)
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
