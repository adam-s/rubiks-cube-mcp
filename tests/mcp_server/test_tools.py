"""End-to-end tests for the FastMCP cube tools.

The cube tools are stateless transformers: each call takes a facelet (or none,
for scramble) and returns a new facelet. The driving harness owns identity
and persistence. We exercise the real MCP protocol path via the in-process
transport.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from mcp.shared.memory import create_connected_server_and_client_session

SOLVED = "U" * 9 + "R" * 9 + "F" * 9 + "D" * 9 + "L" * 9 + "B" * 9


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _text(result) -> dict:
    assert not result.isError, f"tool errored: {result}"
    return json.loads(result.content[0].text)


@pytest.mark.anyio
async def test_apply_moves_pure_returns_new_facelet():
    from mcp_server.tools import mcp

    async with create_connected_server_and_client_session(mcp._mcp_server) as session:
        await session.initialize()

        applied = _text(
            await session.call_tool("apply_moves", {"facelet": SOLVED, "moves": "R U R' U'"})
        )
        assert applied["is_solved"] is False
        assert applied["facelet"] != SOLVED


@pytest.mark.anyio
async def test_apply_moves_threaded_facelet_persists_state():
    from mcp_server.tools import mcp

    async with create_connected_server_and_client_session(mcp._mcp_server) as session:
        await session.initialize()
        facelet = SOLVED
        for _ in range(6):
            r = _text(
                await session.call_tool("apply_moves", {"facelet": facelet, "moves": "R U R' U'"})
            )
            facelet = r["facelet"]
        # Six sexies = identity.
        assert facelet == SOLVED


@pytest.mark.anyio
async def test_scramble_returns_facelet_and_moves():
    from mcp_server.tools import mcp

    async with create_connected_server_and_client_session(mcp._mcp_server) as session:
        await session.initialize()
        s = _text(await session.call_tool("scramble", {"length": 10, "seed": 42}))
        assert len(s["facelet"]) == 54
        assert s["facelet"] != SOLVED
        assert len(s["scramble_moves"].split()) == 10


@pytest.mark.anyio
async def test_solve_hint_on_solved_is_empty():
    from mcp_server.tools import mcp

    async with create_connected_server_and_client_session(mcp._mcp_server) as session:
        await session.initialize()
        hint = _text(await session.call_tool("solve_hint", {"facelet": SOLVED}))
        assert hint["hint"] == ""


@pytest.mark.anyio
async def test_solve_hint_yields_applicable_sequence():
    from mcp_server.tools import mcp

    async with create_connected_server_and_client_session(mcp._mcp_server) as session:
        await session.initialize()
        s = _text(await session.call_tool("scramble", {"length": 12, "seed": 7}))
        hint = _text(await session.call_tool("solve_hint", {"facelet": s["facelet"]}))
        assert hint["hint"]
        applied = _text(
            await session.call_tool("apply_moves", {"facelet": s["facelet"], "moves": hint["hint"]})
        )
        assert applied["is_solved"] is True


@pytest.mark.anyio
async def test_apply_moves_invalid_returns_error():
    from mcp_server.tools import mcp

    async with create_connected_server_and_client_session(mcp._mcp_server) as session:
        await session.initialize()
        r = _text(await session.call_tool("apply_moves", {"facelet": SOLVED, "moves": "Q"}))
        assert "error" in r
        # Facelet stays unchanged on error.
        assert r["facelet"] == SOLVED


@pytest.mark.anyio
async def test_solve_hint_invalid_returns_error():
    """Symmetric to apply_moves: a structurally invalid 54-char string must
    surface as a structured {"error": ...} payload, not a propagated tool
    exception. LLM agents recover from a JSON error; they don't recover
    from a transport-level tool failure."""
    from mcp_server.tools import mcp

    bad = "X" * 54  # not a valid color permutation
    async with create_connected_server_and_client_session(mcp._mcp_server) as session:
        await session.initialize()
        r = _text(await session.call_tool("solve_hint", {"facelet": bad}))
        assert "error" in r
        assert r["facelet"] == bad


@pytest.mark.anyio
async def test_no_side_effects_when_run_env_unset(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Without RUBIKS_RUN_ID, server writes nothing to observe."""
    monkeypatch.setenv("RUBIKS_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("RUBIKS_RUN_ID", raising=False)
    monkeypatch.delenv("RUBIKS_SESSION_ID", raising=False)
    monkeypatch.delenv("RUBIKS_WORKSPACE", raising=False)

    from mcp_server.tools import mcp

    async with create_connected_server_and_client_session(mcp._mcp_server) as session:
        await session.initialize()
        await session.call_tool("apply_moves", {"facelet": SOLVED, "moves": "R"})

    workspaces = tmp_path / "workspaces"
    if workspaces.exists():
        # Allowed to exist (data_dir creates dirs eagerly), but no JSONL files.
        for p in workspaces.rglob("*.jsonl"):
            raise AssertionError(f"unexpected JSONL written: {p}")


@pytest.mark.anyio
async def test_side_channel_logs_when_run_env_set(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """With RUBIKS_RUN_ID/SESSION_ID/PROJECT set, server appends tool_call events."""
    monkeypatch.setenv("RUBIKS_DATA_DIR", str(tmp_path))
    import observe

    sid = observe.start_session(workspace="demo")
    run = observe.start_run(workspace="demo", session_id=sid)
    for k, v in run.env().items():
        monkeypatch.setenv(k, v)

    from mcp_server.tools import mcp

    async with create_connected_server_and_client_session(mcp._mcp_server) as session:
        await session.initialize()
        await session.call_tool("apply_moves", {"facelet": SOLVED, "moves": "R"})
        await session.call_tool("scramble", {"length": 5, "seed": 1})

    events = [json.loads(line) for line in run.path.read_text().splitlines() if line.strip()]
    tool_calls = [e for e in events if e["kind"] == "tool_call"]
    assert [e["tool"] for e in tool_calls] == ["apply_moves", "scramble"]
    assert all("latency_ms" in e and "ok" in e for e in tool_calls)
