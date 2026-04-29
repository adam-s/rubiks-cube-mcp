"""mcp_control tool wire-shape tests.

Each MCP tool delegates to one method on `mcp_control.tools.Client`.
We construct a Client backed by httpx.MockTransport so each call
records exactly one request — assert path, method, and body shape.

The Client + tool handlers are async (FastMCP runs them on its own
event loop; a sync handler that wrapped `asyncio.run()` blew up at
runtime — see test_tool_runs_inside_running_event_loop below). All
tests run via pytest.mark.anyio so awaits work naturally.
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


# ---- Read tools -----------------------------------------------------------


async def test_dashboard_health_pings_healthz():
    c, captured = _client_with(lambda req: _json_response({"ok": True}))
    out = await c.health()
    assert out == {"ok": True}
    assert len(captured) == 1
    assert captured[0].method == "GET"
    assert captured[0].url.path == "/healthz"


async def test_list_workspaces_get_no_body():
    c, captured = _client_with(
        lambda req: _json_response([{"id": "default", "name": "default"}])
    )
    out = await c.list_workspaces()
    assert out[0]["id"] == "default"
    assert captured[0].method == "GET"
    assert captured[0].url.path == "/api/workspaces"


async def test_get_workspace_path():
    c, captured = _client_with(
        lambda req: _json_response({"id": "ws1", "name": "ws1"})
    )
    await c.get_workspace("ws1")
    assert captured[0].url.path == "/api/workspaces/ws1"


async def test_create_workspace_post_body():
    c, captured = _client_with(
        lambda req: _json_response({"id": "ws1", "name": "Workspace 1"})
    )
    await c.create_workspace("ws1", name="Workspace 1")
    body = json.loads(captured[0].content)
    assert captured[0].method == "POST"
    assert captured[0].url.path == "/api/workspaces"
    assert body == {"id": "ws1", "name": "Workspace 1"}


async def test_create_workspace_defaults_name_to_id():
    c, captured = _client_with(
        lambda req: _json_response({"id": "ws1", "name": "ws1"})
    )
    await c.create_workspace("ws1")
    body = json.loads(captured[0].content)
    assert body == {"id": "ws1", "name": "ws1"}


async def test_delete_workspace_uses_DELETE_verb():
    c, captured = _client_with(lambda req: _json_response({"ok": True, "id": "ws1"}))
    await c.delete_workspace("ws1")
    assert captured[0].method == "DELETE"
    assert captured[0].url.path == "/api/workspaces/ws1"


# ---- Prompts --------------------------------------------------------------


async def test_list_prompts_path():
    c, captured = _client_with(lambda req: _json_response([]))
    await c.list_prompts("ws1")
    assert captured[0].url.path == "/api/workspaces/ws1/prompts"


async def test_get_prompt_path():
    c, captured = _client_with(
        lambda req: _json_response({"id": "p1", "versions": []})
    )
    await c.get_prompt("ws1", "p1")
    assert captured[0].url.path == "/api/workspaces/ws1/prompts/p1"


async def test_create_prompt_posts_minimal_body():
    """The POST body must NOT carry an `id` field — that's how the
    backend distinguishes 'mint new prompt at v1' from 'append a new
    version to an existing prompt'.
    """
    c, captured = _client_with(
        lambda req: _json_response({"id": "p1", "name": "test", "head_version_id": "v1"})
    )
    await c.create_prompt("ws1", "test", "body-text", tags=["a", "b"])
    body = json.loads(captured[0].content)
    assert "id" not in body
    assert body == {"name": "test", "body": "body-text", "tags": ["a", "b"]}


async def test_add_prompt_version_posts_with_id():
    """Twin of create_prompt: presence of `id` switches the backend
    branch to 'new version on existing prompt'."""
    c, captured = _client_with(
        lambda req: _json_response({"id": "p1", "head_version_id": "v2"})
    )
    await c.add_prompt_version("ws1", "p1", "v2 body")
    body = json.loads(captured[0].content)
    assert body == {"id": "p1", "body": "v2 body"}


async def test_delete_prompt_uses_DELETE():
    c, captured = _client_with(lambda req: _json_response({"ok": True, "id": "p1"}))
    await c.delete_prompt("ws1", "p1")
    assert captured[0].method == "DELETE"
    assert captured[0].url.path == "/api/workspaces/ws1/prompts/p1"


# ---- Agents ---------------------------------------------------------------


async def test_create_agent_omits_optional_fields_when_none():
    """`provider=fake` agents have no `model` and may have no
    `prompt_id`. The wire body should omit those keys rather than
    sending nulls — backend validation is stricter on `null` than on
    `missing` for some fields.
    """
    c, captured = _client_with(
        lambda req: _json_response({"id": "a1", "name": "a", "provider": "fake"})
    )
    await c.create_agent("ws1", "fake-agent", "fake")
    body = json.loads(captured[0].content)
    assert "model" not in body
    assert "prompt_id" not in body
    assert body["provider"] == "fake"
    assert body["kind"] == "solver"
    assert body["tool_set"] == "cube"


async def test_create_agent_sends_model_and_prompt_id_when_provided():
    c, captured = _client_with(
        lambda req: _json_response({"id": "a1", "name": "a"})
    )
    await c.create_agent(
        "ws1", "openai-agent", "openai", model="gpt-4o-mini", prompt_id="p1"
    )
    body = json.loads(captured[0].content)
    assert body["model"] == "gpt-4o-mini"
    assert body["prompt_id"] == "p1"


# ---- Runs -----------------------------------------------------------------


async def test_launch_run_minimal_body():
    c, captured = _client_with(
        lambda req: _json_response(
            [{"run_id": "r1", "session_id": "s1", "workspace": "ws1"}]
        )
    )
    out = await c.launch_run(
        workspace="ws1",
        provider="fake",
        prompt_id="p1",
        fake_seed=42,
        fake_scenario="perfect",
    )
    assert out[0]["run_id"] == "r1"
    body = json.loads(captured[0].content)
    assert captured[0].method == "POST"
    assert captured[0].url.path == "/api/workspaces/ws1/runs"
    assert body["workspace"] == "ws1"
    assert body["provider"] == "fake"
    assert body["prompt_id"] == "p1"
    assert body["fake_seed"] == 42
    assert body["fake_scenario"] == "perfect"
    assert body["max_turns"] == 20
    assert body["config_override"] == {"budget_usd": 0.05}
    # Optional fields omitted when None — same shape contract as agent.
    assert "model" not in body
    assert "agent_id" not in body
    assert "prompt_version_id" not in body


async def test_cancel_run_path_and_method():
    c, captured = _client_with(lambda req: _json_response({"ok": True}))
    await c.cancel_run("r1")
    assert captured[0].method == "POST"
    assert captured[0].url.path == "/api/runs/r1/cancel"


async def test_get_recent_runs_passes_limit_query_param():
    c, captured = _client_with(lambda req: _json_response([]))
    await c.get_recent_runs("ws1", limit=10)
    assert captured[0].url.path == "/api/workspaces/ws1/runs/recent"
    assert captured[0].url.params["limit"] == "10"


async def test_get_summary_path():
    c, captured = _client_with(lambda req: _json_response({"run_id": "r1"}))
    await c.get_summary("ws1", "s1", "r1")
    assert captured[0].url.path == "/api/workspaces/ws1/sessions/s1/runs/r1/summary"


async def test_get_run_events_unwraps_envelope():
    """REGRESSION: the run-detail endpoint returns `{events: [...]}`,
    not a bare list. The tool's declared return type is `list[dict]`
    so the Client must unwrap the envelope — otherwise FastMCP
    pydantic-validates the response and raises before the LLM ever
    sees the events. (Discovered live during journey #2 — calling
    the tool against a real run errored on `Input should be a valid
    list`.)"""
    events = [
        {"ts_ns": 1, "kind": "run_start"},
        {"ts_ns": 2, "kind": "tool_call"},
    ]
    c, _ = _client_with(lambda req: _json_response({"events": events}))
    out = await c.get_run_events("ws1", "s1", "r1")
    assert isinstance(out, list)
    assert out == [
        {"ts_ns": 1, "kind": "run_start", "run_id": "r1", "event_id": "r1-1-run_start"},
        {"ts_ns": 2, "kind": "tool_call", "run_id": "r1", "event_id": "r1-2-tool_call"},
    ]


async def test_wait_run_returns_summary_when_run_drains():
    """wait_run polls /api/runs/active until the run id is gone, then
    fetches /summary. Pin the happy path: first poll shows the run
    active, second poll shows it absent, summary returned.
    """
    state = {"polls": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/api/runs/active":
            state["polls"] += 1
            if state["polls"] == 1:
                return _json_response([{"run_id": "r1"}])
            return _json_response([])
        if req.url.path.endswith("/summary"):
            return _json_response(
                {"run_id": "r1", "status": "solved", "turns": 3}
            )
        raise AssertionError(f"unexpected request: {req.url.path}")

    c, _ = _client_with(handler)
    out = await c.wait_run("ws1", "s1", "r1", timeout_s=5.0, poll_s=0.01)
    assert out["status"] == "solved"
    assert "wait_timed_out" not in out
    assert state["polls"] >= 2


async def test_wait_run_marks_timeout_when_run_never_drains():
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/api/runs/active":
            return _json_response([{"run_id": "r1"}])
        if req.url.path.endswith("/summary"):
            return _json_response(
                {"run_id": "r1", "status": "starting", "turns": 0}
            )
        raise AssertionError(f"unexpected request: {req.url.path}")

    c, _ = _client_with(handler)
    out = await c.wait_run("ws1", "s1", "r1", timeout_s=0.1, poll_s=0.01)
    assert out["wait_timed_out"] is True
    assert out["status"] == "starting"


# ---- Player-piano UI commands --------------------------------------------


async def test_ui_command_posts_to_ui_command_endpoint():
    c, captured = _client_with(
        lambda req: _json_response(
            {"ok": True, "type": "navigate", "delivered_to": 1}
        )
    )
    out = await c.ui_command(
        "navigate",
        {"workspace": "ws1", "session_id": "s1", "run_id": "r1"},
    )
    assert captured[0].method == "POST"
    assert captured[0].url.path == "/api/ui/command"
    body = json.loads(captured[0].content)
    assert body == {
        "type": "navigate",
        "payload": {"workspace": "ws1", "session_id": "s1", "run_id": "r1"},
    }
    # Closed-loop signal flows through unmodified — the LLM caller
    # branches on `delivered_to == 0` to detect "nobody's listening".
    assert out["delivered_to"] == 1


async def test_ui_command_carries_scrub_to_payload():
    """Narration verb wire shape: scrub_to publishes `{t: int}`."""
    c, captured = _client_with(
        lambda req: _json_response(
            {"ok": True, "type": "scrub_to", "delivered_to": 1}
        )
    )
    await c.ui_command("scrub_to", {"t": 1234567890})
    assert captured[0].url.path == "/api/ui/command"
    body = json.loads(captured[0].content)
    assert body == {"type": "scrub_to", "payload": {"t": 1234567890}}


async def test_ui_command_carries_focus_event_payload():
    c, captured = _client_with(
        lambda req: _json_response(
            {"ok": True, "type": "focus_event", "delivered_to": 1}
        )
    )
    await c.ui_command("focus_event", {"event_id": "evt-7"})
    body = json.loads(captured[0].content)
    assert body == {"type": "focus_event", "payload": {"event_id": "evt-7"}}


async def test_ui_command_carries_set_active_prompt_payload():
    c, captured = _client_with(
        lambda req: _json_response(
            {"ok": True, "type": "set_active_prompt", "delivered_to": 1}
        )
    )
    await c.ui_command(
        "set_active_prompt",
        {"workspace": "ws1", "prompt_id": "p1", "version_id": "v1"},
    )
    body = json.loads(captured[0].content)
    assert body == {
        "type": "set_active_prompt",
        "payload": {"workspace": "ws1", "prompt_id": "p1", "version_id": "v1"},
    }


async def test_ui_command_carries_set_sidebar_tab_payload():
    c, captured = _client_with(
        lambda req: _json_response(
            {"ok": True, "type": "set_sidebar_tab", "delivered_to": 1}
        )
    )
    await c.ui_command("set_sidebar_tab", {"tab": "library"})
    body = json.loads(captured[0].content)
    assert body == {"type": "set_sidebar_tab", "payload": {"tab": "library"}}


async def test_ui_command_carries_set_vd_tab_payload():
    c, captured = _client_with(
        lambda req: _json_response(
            {"ok": True, "type": "set_vd_tab", "delivered_to": 1}
        )
    )
    await c.ui_command("set_vd_tab", {"tab": "diff"})
    body = json.loads(captured[0].content)
    assert body == {"type": "set_vd_tab", "payload": {"tab": "diff"}}


async def test_ui_command_carries_open_dialog_payload():
    c, captured = _client_with(
        lambda req: _json_response(
            {"ok": True, "type": "open_dialog", "delivered_to": 1}
        )
    )
    await c.ui_command("open_dialog", {"dialog": "launcher"})
    body = json.loads(captured[0].content)
    assert body == {"type": "open_dialog", "payload": {"dialog": "launcher"}}


async def test_ui_command_carries_set_playing_payload():
    c, captured = _client_with(
        lambda req: _json_response(
            {"ok": True, "type": "set_playing", "delivered_to": 1}
        )
    )
    await c.ui_command("set_playing", {"playing": True})
    body = json.loads(captured[0].content)
    assert body == {"type": "set_playing", "payload": {"playing": True}}


async def test_ui_get_state_reads_state_endpoint():
    """ui_get_state hits GET /api/ui/state and returns the
    {last_command, subscriber_count} shape the dashboard exposes."""
    payload = {
        "last_command": {
            "type": "navigate",
            "payload": {"workspace": "ws1"},
            "ts_ns": 1700000000000000000,
        },
        "subscriber_count": 2,
    }
    c, captured = _client_with(lambda req: _json_response(payload))
    out = await c.ui_get_state()
    assert captured[0].method == "GET"
    assert captured[0].url.path == "/api/ui/state"
    assert out == payload


async def test_ui_set_view_mode_validates_mode():
    """ui_set_view_mode is the one place the MCP layer adds validation —
    the wire schema enforces the same set, but rejecting bad input
    pre-flight gives the LLM a clearer error.
    """
    from mcp_control.tools import ui_set_view_mode

    with pytest.raises(ValueError, match="mode must be"):
        await ui_set_view_mode("not-a-real-view")


async def test_ui_navigate_to_prompt_sends_prompt_payload():
    """REGRESSION: this helper used to build {prompt_id, version_id}
    and then drop both fields by publishing a run-shaped navigate
    command with only {workspace}. It must now send a prompt-shaped
    command after switching to prompts view.
    """
    from mcp_control.tools import _client, _set_client, ui_navigate_to_prompt

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        return _json_response(
            {"ok": True, "type": body["type"], "delivered_to": 1}
        )

    transport, captured = _record_transport(handler)
    original = _client
    try:
        _set_client(t.Client(base_url="http://test", transport=transport))
        out = await ui_navigate_to_prompt("ws1", "p1", version_id="v1")
    finally:
        _set_client(original)

    assert out["type"] == "set_active_prompt"
    assert len(captured) == 2
    first = json.loads(captured[0].content)
    second = json.loads(captured[1].content)
    assert first == {"type": "set_view", "payload": {"mode": "prompts"}}
    assert second == {
        "type": "set_active_prompt",
        "payload": {"workspace": "ws1", "prompt_id": "p1", "version_id": "v1"},
    }


# ---- Error path -----------------------------------------------------------


async def test_4xx_response_raises_with_detail():
    """The Client surfaces the `detail` field from the dashboard's
    error JSON so the LLM sees the human-readable message rather than
    a generic 4xx string.
    """
    c, _ = _client_with(
        lambda req: _json_response(
            {"detail": "workspace already exists: dup"}, status=409
        )
    )
    with pytest.raises(httpx.HTTPStatusError, match="workspace already exists"):
        await c.create_workspace("dup")


# ---- Regression: FastMCP runtime path -------------------------------------


async def test_tool_runs_inside_running_event_loop():
    """REGRESSION: the registered MCP tool handlers must be callable
    from inside a running asyncio event loop.

    Pre-fix, every `Client.<verb>()` wrapped `asyncio.run(self._request(...))`
    — fine in unit tests (no loop running) but raises
    `RuntimeError: asyncio.run() cannot be called from a running event
    loop` the moment FastMCP dispatches a tool call. This test sits on
    the FastMCP runtime path: we're inside an event loop (anyio backs
    this test) and we invoke a registered handler exactly the way the
    server would.
    """
    from mcp_control.tools import _client, _set_client, dashboard_health

    transport, _captured = _record_transport(
        lambda req: _json_response({"ok": True})
    )
    original = _client
    try:
        _set_client(t.Client(base_url="http://test", transport=transport))
        out = await dashboard_health()
        assert out == {"ok": True}
    finally:
        _set_client(original)
