"""HTTP-route tests for the evolution-loop endpoints.

Exercises the wire shape — request/response JSON, status codes, gate
enforcement. Behavior is covered by `test_orchestrator.py` (service-
level); these are thin "the route is wired and validates correctly"
checks plus a focused stop_all-via-HTTP test.

The orchestrator service singleton in `api.py` is constructed against
a real OpenAI-backed callable. We swap it out per-test with a
`_ScriptedOrchestrator` so no network calls happen.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from dashboard import api as api_mod
from dashboard.app import app
from dashboard.services.orchestrator import (
    OrchestratorPlan,
    OrchestratorService,
)
from fastapi.testclient import TestClient

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def gate_on(monkeypatch):
    monkeypatch.setenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", "1")
    yield


@pytest.fixture(autouse=True)
def fresh_registry():
    api_mod.registry._by_id.clear()
    yield
    api_mod.registry._by_id.clear()


class _ScriptedOrchestrator:
    """No-network OrchestratorCallable for tests."""

    def __init__(self, body_factory: Callable[[int], str] | None = None) -> None:
        self._counter = 0
        self._body_factory = body_factory or (lambda i: f"iter-{i} body")

    async def __call__(self, **_: Any) -> OrchestratorPlan:
        i = self._counter
        self._counter += 1
        return OrchestratorPlan(
            body=self._body_factory(i),
            cost_usd=0.0001,
            tokens_in=10,
            tokens_out=5,
        )


@pytest.fixture
def stub_orchestrator(monkeypatch):
    """Replace api.py's `_orchestrator_service` with one that uses a
    scripted callable + a fake harness, so route tests never touch
    OpenAI or the real harness. Each test gets its own service and
    hence its own `_loops`/`_tasks` map — no cross-test bleed.

    Also lowers the run-poll interval so background loop tasks don't
    wedge teardown for the default 2-second poll.
    """
    from dashboard.realtime import Hub
    from dashboard.services.realtime import RealtimeService

    monkeypatch.setattr(
        "dashboard.services.orchestrator._RUN_POLL_INTERVAL_S", 0.02
    )
    fresh = OrchestratorService(
        registry=api_mod.registry,
        realtime=RealtimeService(Hub()),
        orchestrator_callable=_ScriptedOrchestrator(),
        # Stub launch and summarize so no real run is spawned.
        launch_fn=_FakeLaunch(api_mod.registry).launch,
        summarize_fn=_fake_summarize,
    )
    monkeypatch.setattr(api_mod, "_orchestrator_service", fresh)
    yield fresh


class _FakeLaunch:
    def __init__(self, registry):
        self.registry = registry
        self._n = 0

    async def launch(self, spec, *, registry, publish=None):
        import asyncio
        import time as _time

        from dashboard.control import RunHandle

        self._n += 1
        run_id = f"r{self._n:03d}"
        session_id = f"s{self._n:03d}"

        async def _noop() -> None:
            await asyncio.sleep(0.01)

        task = asyncio.create_task(_noop(), name=f"fake:{run_id}")
        h = RunHandle(
            run_id=run_id,
            workspace=spec.workspace,
            session_id=session_id,
            kind="fake",
            task=task,
            parent_run_id=spec.parent_run_id,
            started_ns=_time.time_ns(),
            meta={
                "provider": "fake",
                "loop_id": spec.loop_id,
                "iteration_index": spec.iteration_index,
            },
        )
        await registry.register(h)
        return [{"run_id": run_id, "workspace": spec.workspace, "session_id": session_id}]


def _fake_summarize(workspace: str, session_id: str, run_id: str, **_: Any) -> dict[str, Any]:
    # Always "active" so the loop is parked in await_run_terminal
    # forever. Tests that need the loop to remain `running` (e.g. the
    # 409-on-concurrent-start check) rely on this; tests that need a
    # terminal status drive it via stop_all. Service-level behavior is
    # exhaustively covered in test_orchestrator.py — here we only care
    # that routes round-trip.
    return {"status": "active"}


def _seed_prompt(client: TestClient, workspace: str = "ws-routes") -> str:
    """Create the workspace + a target prompt; return the prompt id."""
    client.post("/api/workspaces", json={"id": workspace, "name": workspace})
    r = client.post(
        f"/api/workspaces/{workspace}/prompts",
        json={"name": "target", "body": "v1 body"},
    )
    assert r.status_code == 200, r.text
    return r.json()["id"]


# ── Tests ──────────────────────────────────────────────────────────


def test_start_loop_validates_required_cost_budget(
    gate_on, isolated_data_dir, stub_orchestrator
):
    """Pydantic must reject a body that omits cost_budget_usd."""
    c = TestClient(app)
    pid = _seed_prompt(c)
    r = c.post(
        "/api/workspaces/ws-routes/loops",
        json={
            "target_prompt_id": pid,
            "orchestrator_agent_id": "orch",
            "solver_agent_id": "solv",
            "iteration_budget": 3,
            # cost_budget_usd intentionally absent
        },
    )
    assert r.status_code == 400
    assert "cost_budget_usd" in r.text


def test_start_loop_validates_positive_cost_budget(
    gate_on, isolated_data_dir, stub_orchestrator
):
    c = TestClient(app)
    pid = _seed_prompt(c)
    r = c.post(
        "/api/workspaces/ws-routes/loops",
        json={
            "target_prompt_id": pid,
            "orchestrator_agent_id": "orch",
            "solver_agent_id": "solv",
            "iteration_budget": 3,
            "cost_budget_usd": 0.0,
        },
    )
    assert r.status_code == 400


def test_start_loop_gate_off_returns_403(monkeypatch, isolated_data_dir, stub_orchestrator):
    monkeypatch.delenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", raising=False)
    c = TestClient(app)
    # Even the start route requires the launch gate.
    r = c.post(
        "/api/workspaces/any/loops",
        json={
            "target_prompt_id": "p",
            "orchestrator_agent_id": "o",
            "solver_agent_id": "s",
            "iteration_budget": 1,
            "cost_budget_usd": 0.01,
        },
    )
    assert r.status_code == 403


def test_start_then_list_then_get_round_trip(
    gate_on, isolated_data_dir, stub_orchestrator
):
    c = TestClient(app)
    pid = _seed_prompt(c)
    r = c.post(
        "/api/workspaces/ws-routes/loops",
        json={
            "target_prompt_id": pid,
            "orchestrator_agent_id": "orch",
            "solver_agent_id": "solv",
            "iteration_budget": 1,
            "cost_budget_usd": 0.01,
        },
    )
    assert r.status_code == 200, r.text
    started = r.json()
    loop_id = started["id"]
    # cost_budget_usd must round-trip in the response so the UI can
    # render the budget without a second fetch.
    assert started["cost_budget_usd"] == 0.01

    r = c.get("/api/workspaces/ws-routes/loops")
    assert r.status_code == 200
    listed = r.json()
    assert any(lp["id"] == loop_id for lp in listed)

    r = c.get(f"/api/workspaces/ws-routes/loops/{loop_id}")
    assert r.status_code == 200
    assert r.json()["id"] == loop_id

    # Cleanup so the loop's task doesn't leak between tests.
    c.post("/api/workspaces/ws-routes/loops/stop_all")


def test_start_rejects_concurrent_loop_on_same_target_returns_409(
    gate_on, isolated_data_dir, stub_orchestrator
):
    c = TestClient(app)
    pid = _seed_prompt(c)
    body = {
        "target_prompt_id": pid,
        "orchestrator_agent_id": "orch",
        "solver_agent_id": "solv",
        "iteration_budget": 5,
        "cost_budget_usd": 1.0,
    }
    r1 = c.post("/api/workspaces/ws-routes/loops", json=body)
    assert r1.status_code == 200, r1.text
    r2 = c.post("/api/workspaces/ws-routes/loops", json=body)
    assert r2.status_code == 409
    # Cleanup.
    c.post("/api/workspaces/ws-routes/loops/stop_all")


def test_get_loop_returns_404_for_unknown(
    gate_on, isolated_data_dir, stub_orchestrator
):
    c = TestClient(app)
    _seed_prompt(c)
    r = c.get("/api/workspaces/ws-routes/loops/nope")
    assert r.status_code == 404


def test_stop_all_global_returns_stopped_orphaned_shape(
    gate_on, isolated_data_dir, stub_orchestrator
):
    """The global emergency stop returns the documented shape and is
    idempotent. No live loops in this test so both lists are empty —
    we're checking the wire shape, not behavior (covered in service
    tests)."""
    c = TestClient(app)
    r = c.post("/api/loops/stop_all")
    assert r.status_code == 200
    body = r.json()
    assert "stopped" in body and isinstance(body["stopped"], list)
    assert "orphaned" in body and isinstance(body["orphaned"], list)
    # Idempotent: second call same shape.
    r2 = c.post("/api/loops/stop_all")
    assert r2.status_code == 200
    assert r2.json() == {"stopped": [], "orphaned": []}


def test_stop_all_workspace_route_is_separate_from_global(
    gate_on, isolated_data_dir, stub_orchestrator
):
    c = TestClient(app)
    r = c.post("/api/workspaces/ws-routes/loops/stop_all")
    assert r.status_code == 200
    body = r.json()
    assert set(body.keys()) >= {"stopped", "orphaned"}


def test_loops_active_route_returns_running_loops(
    gate_on, isolated_data_dir, stub_orchestrator
):
    """`GET /api/loops/active` lists every running loop across every
    workspace — this is what the TopBar EmergencyStopButton hits on
    mount + after a hard refresh, before any WS event has arrived."""
    c = TestClient(app)
    pid = _seed_prompt(c, workspace="ws-active")
    body = {
        "target_prompt_id": pid,
        "orchestrator_agent_id": "orch",
        "solver_agent_id": "solv",
        "iteration_budget": 5,
        "cost_budget_usd": 0.5,
    }
    r1 = c.post("/api/workspaces/ws-active/loops", json=body)
    assert r1.status_code == 200, r1.text
    loop_id = r1.json()["id"]

    r = c.get("/api/loops/active")
    assert r.status_code == 200
    active = r.json()
    matched = [lp for lp in active if lp["loop_id"] == loop_id]
    assert len(matched) == 1, f"loop missing from /api/loops/active: {active}"
    entry = matched[0]
    assert entry["workspace"] == "ws-active"
    assert entry["target_prompt_id"] == pid
    assert entry["iteration_budget"] == 5
    assert entry["cost_budget_usd"] == 0.5
    assert "iteration" in entry
    assert "cost_used_usd" in entry

    # After cancel, the loop disappears from /api/loops/active.
    c.post("/api/workspaces/ws-active/loops/stop_all")
    r = c.get("/api/loops/active")
    assert r.status_code == 200
    remaining = [lp for lp in r.json() if lp["loop_id"] == loop_id]
    assert remaining == []


def test_loop_record_carries_session_id(
    gate_on, isolated_data_dir, stub_orchestrator
):
    """Every started loop has a session_id minted up-front so all of
    its iterations' runs (orchestrator + solver) live under one
    browseable session."""
    c = TestClient(app)
    pid = _seed_prompt(c, workspace="ws-sess")
    r = c.post(
        "/api/workspaces/ws-sess/loops",
        json={
            "target_prompt_id": pid,
            "orchestrator_agent_id": "orch",
            "solver_agent_id": "solv",
            "iteration_budget": 1,
            "cost_budget_usd": 0.01,
        },
    )
    assert r.status_code == 200, r.text
    sid = r.json().get("session_id")
    assert sid, f"loop response missing session_id: {r.json()}"
    c.post("/api/workspaces/ws-sess/loops/stop_all")
