"""Workspace-level WebSocket: receives lifecycle messages."""

from __future__ import annotations

import pytest
from dashboard import api as api_mod
from dashboard.app import app
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def fresh_registry():
    api_mod.registry._by_id.clear()
    yield
    api_mod.registry._by_id.clear()


def _consume_initial_resync(ws) -> dict:
    """Phase 5: first message a fresh subscriber receives is `resync`
    carrying the server's epoch + current seq."""
    first = ws.receive_json()
    assert first["type"] == "resync"
    assert first.get("reason") == "fresh"
    assert isinstance(first.get("epoch"), str)
    return first


def test_workspace_ws_publish_round_trip(isolated_data_dir):
    with TestClient(app) as c:
        with c.websocket_connect("/ws/workspaces/default") as ws:
            _consume_initial_resync(ws)
            async def _pub() -> None:
                await api_mod.hub.publish_workspace(
                    "default",
                    {"type": "run_started", "run_id": "abc", "workspace": "default"},
                )

            c.portal.call(_pub)
            msg = ws.receive_json()
            assert msg["type"] == "run_started"
            assert msg["run_id"] == "abc"
            # Phase 5 envelope: every workspace message carries epoch + seq + ts_ns.
            assert isinstance(msg.get("epoch"), str)
            assert isinstance(msg.get("seq"), int)
            assert isinstance(msg.get("ts_ns"), int)


def test_run_cancelled_message_published_on_cancel(monkeypatch, isolated_data_dir):
    monkeypatch.setenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", "1")
    with TestClient(app) as c:
        with c.websocket_connect("/ws/workspaces/default") as ws:
            _consume_initial_resync(ws)
            async def _setup() -> None:
                import asyncio
                import time as _t

                from dashboard.control import RunHandle

                async def _stalled():
                    await asyncio.sleep(60)

                task = asyncio.create_task(_stalled())
                handle = RunHandle(
                    run_id="rid-cancel",
                    workspace="default",
                    session_id="sid-x",
                    kind="fake",
                    task=task,
                    started_ns=_t.time_ns(),
                )
                await api_mod.registry.register(handle)

            c.portal.call(_setup)

            r = c.post("/api/runs/rid-cancel/cancel")
            assert r.status_code == 200

            msg = ws.receive_json()
            assert msg["type"] == "run_cancelled"
            assert msg["run_id"] == "rid-cancel"


# ---- Phase 5: resumable WebSocket protocol ---------------------------------


def test_resume_with_valid_seq_replays_gap(isolated_data_dir):
    """Connect, observe a few messages, disconnect, reconnect with the
    last-seen `(epoch, seq)`. Server replays the messages the client
    missed inside `resume_start` / `resume_end` brackets.
    """
    with TestClient(app) as c:
        epoch: str | None = None
        last_seq = 0
        with c.websocket_connect("/ws/workspaces/default") as ws:
            initial = _consume_initial_resync(ws)
            epoch = initial["epoch"]

            async def _pub_n(n: int) -> None:
                for i in range(n):
                    await api_mod.hub.publish_workspace(
                        "default",
                        {"type": "run_started", "run_id": f"r{i}", "workspace": "default"},
                    )

            c.portal.call(_pub_n, 3)
            for _ in range(3):
                msg = ws.receive_json()
                assert msg["type"] == "run_started"
                last_seq = msg["seq"]

        # Reconnect with the last seq seen (= 3).
        url = f"/ws/workspaces/default?since_epoch={epoch}&since_seq={last_seq}"

        # Publish two more messages BEFORE reconnect so they sit in the ring
        # waiting to be replayed.
        async def _pub_more() -> None:
            for i in range(3, 5):
                await api_mod.hub.publish_workspace(
                    "default",
                    {"type": "run_started", "run_id": f"r{i}", "workspace": "default"},
                )

        c.portal.call(_pub_more)

        with c.websocket_connect(url) as ws2:
            start = ws2.receive_json()
            assert start["type"] == "resume_start"
            assert start["from_seq"] == last_seq + 1
            replayed: list[dict] = []
            while True:
                msg = ws2.receive_json()
                if msg["type"] == "resume_end":
                    break
                replayed.append(msg)
            ids = [m["run_id"] for m in replayed]
            assert ids == ["r3", "r4"]


def test_resume_with_unknown_epoch_returns_resync(isolated_data_dir):
    """Stale epoch (e.g. server restarted) → server returns `resync`
    instead of replaying. Client treats this as 'snapshot from scratch'."""
    with TestClient(app) as c:
        with c.websocket_connect(
            "/ws/workspaces/default?since_epoch=stale&since_seq=42"
        ) as ws:
            msg = ws.receive_json()
            assert msg["type"] == "resync"
            assert msg.get("reason") == "epoch_mismatch"
            assert msg["epoch"] != "stale"
