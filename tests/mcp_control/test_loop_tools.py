"""Wire-shape tests for the evolution-loop MCP tools.

Mirrors `test_tools.py` patterns — backs Client with httpx.MockTransport,
asserts each tool sends the right method/path/body. Behavior of the
loop itself is covered exhaustively in `test_orchestrator.py` and
`test_orchestrator_routes.py`; these tests are about the MCP-tool to
HTTP-route hand-off.
"""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from mcp_control import tools as t

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def _record_transport(
    handler,
) -> tuple[httpx.MockTransport, list[httpx.Request]]:
    captured: list[httpx.Request] = []

    def _h(req: httpx.Request) -> httpx.Response:
        captured.append(req)
        return handler(req)

    return httpx.MockTransport(_h), captured


def _json_response(payload: Any, status: int = 200) -> httpx.Response:
    return httpx.Response(
        status,
        content=json.dumps(payload),
        headers={"content-type": "application/json"},
    )


def _client_with(
    handler,
) -> tuple[t.Client, list[httpx.Request]]:
    transport, captured = _record_transport(handler)
    return t.Client(base_url="http://test", transport=transport), captured


# ── Read tools ──────────────────────────────────────────────────────


async def test_list_loops_gets_workspace_loops():
    c, captured = _client_with(lambda req: _json_response([{"id": "L1"}]))
    out = await c.list_loops("ws1")
    assert out == [{"id": "L1"}]
    assert captured[0].method == "GET"
    assert captured[0].url.path == "/api/workspaces/ws1/loops"


async def test_get_loop_gets_one_loop():
    c, captured = _client_with(
        lambda req: _json_response({"id": "L1", "status": "running"})
    )
    out = await c.get_loop("ws1", "L1")
    assert out["id"] == "L1"
    assert captured[0].method == "GET"
    assert captured[0].url.path == "/api/workspaces/ws1/loops/L1"


# ── start_loop — load-bearing wire shape ───────────────────────────


async def test_start_loop_posts_required_fields():
    """The body MUST carry cost_budget_usd. If this drops out, the
    server rejects the request and the user thinks they started a
    loop they didn't."""
    c, captured = _client_with(
        lambda req: _json_response({"id": "L1", "status": "running"})
    )
    out = await c.start_loop(
        "ws1",
        target_prompt_id="p1",
        orchestrator_agent_id="o1",
        solver_agent_id="s1",
        iteration_budget=5,
        cost_budget_usd=0.10,
    )
    assert out["id"] == "L1"
    assert captured[0].method == "POST"
    assert captured[0].url.path == "/api/workspaces/ws1/loops"
    body = json.loads(captured[0].content)
    assert body == {
        "target_prompt_id": "p1",
        "orchestrator_agent_id": "o1",
        "solver_agent_id": "s1",
        "iteration_budget": 5,
        "cost_budget_usd": 0.10,
    }
    assert "score_target" not in body  # omitted when None


async def test_start_loop_includes_score_target_when_set():
    c, captured = _client_with(
        lambda req: _json_response({"id": "L2"})
    )
    await c.start_loop(
        "ws1",
        target_prompt_id="p1",
        orchestrator_agent_id="o1",
        solver_agent_id="s1",
        iteration_budget=3,
        cost_budget_usd=0.05,
        score_target=0.5,
    )
    body = json.loads(captured[0].content)
    assert body["score_target"] == 0.5


# ── Stop tools — kill switch ───────────────────────────────────────


async def test_cancel_loop_uses_delete():
    c, captured = _client_with(
        lambda req: _json_response({"stopped": ["r1"], "orphaned": []})
    )
    out = await c.cancel_loop("ws1", "L1")
    assert out["stopped"] == ["r1"]
    assert captured[0].method == "DELETE"
    assert captured[0].url.path == "/api/workspaces/ws1/loops/L1"


async def test_stop_all_loops_workspace_targets_workspace_route():
    c, captured = _client_with(
        lambda req: _json_response({"stopped": [], "orphaned": []})
    )
    out = await c.stop_all_loops_workspace("ws1")
    assert out == {"stopped": [], "orphaned": []}
    assert captured[0].method == "POST"
    assert captured[0].url.path == "/api/workspaces/ws1/loops/stop_all"


async def test_stop_all_loops_global_targets_global_route():
    """The global emergency stop MUST hit the unscoped /api/loops/stop_all
    route — NOT the workspace-scoped one. If this regression slips,
    the user's panic button only stops one workspace's loops while
    others keep spending."""
    c, captured = _client_with(
        lambda req: _json_response({"stopped": ["r1", "r2"], "orphaned": []})
    )
    out = await c.stop_all_loops_global()
    assert out["stopped"] == ["r1", "r2"]
    assert captured[0].method == "POST"
    assert captured[0].url.path == "/api/loops/stop_all"
    # No workspace prefix — that's the whole point.
    assert "/workspaces/" not in captured[0].url.path
