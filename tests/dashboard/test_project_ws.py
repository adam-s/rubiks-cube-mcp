"""Project-level WebSocket: receives lifecycle messages."""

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


def test_project_ws_publish_round_trip(isolated_data_dir):
    """Subscribe via WS, publish via the Hub on the same portal, receive."""
    with TestClient(app) as c:
        with c.websocket_connect("/ws/projects/default") as ws:
            # The TestClient `portal` attribute exposes the anyio portal that
            # owns the app's event loop; we use it to publish from the test
            # thread into the same loop the WS handler runs on.
            async def _pub() -> None:
                await api_mod.hub.publish_project(
                    "default",
                    {"type": "run_started", "run_id": "abc", "project": "default"},
                )

            c.portal.call(_pub)
            msg = ws.receive_json()
            assert msg["type"] == "run_started"
            assert msg["run_id"] == "abc"


def test_run_cancelled_message_published_on_cancel(monkeypatch, isolated_data_dir):
    """POST /api/runs/{rid}/cancel publishes `run_cancelled` to project subs."""
    monkeypatch.setenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", "1")
    with TestClient(app) as c:
        with c.websocket_connect("/ws/projects/default") as ws:
            async def _setup() -> None:
                import asyncio
                import time as _t

                from dashboard.control import RunHandle

                async def _stalled():
                    await asyncio.sleep(60)

                task = asyncio.create_task(_stalled())
                handle = RunHandle(
                    run_id="rid-cancel",
                    project="default",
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
