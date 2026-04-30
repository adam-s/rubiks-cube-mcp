"""MCPSession integration via the in-process MCP transport.

Verifies the harness-side adapter round-trips with the pure cube tools.
"""

from __future__ import annotations

import pytest
from cube import SOLVED

from .conftest import in_process_mcp_session

pytestmark = pytest.mark.anyio


async def test_tool_listing_anthropic_shape():
    async with in_process_mcp_session() as session:
        names = {t["name"] for t in session.tools}
        assert names == {"apply_moves", "scramble", "solve_hint"}
        for t in session.tools:
            assert "description" in t and "input_schema" in t
            assert t["input_schema"].get("type") == "object"


async def test_apply_moves_round_trip():
    async with in_process_mcp_session() as session:
        out = await session.call("apply_moves", {"facelet": SOLVED.facelet, "moves": "R U R' U'"})
        assert out["facelet"] != SOLVED.facelet
        assert out["is_solved"] is False


async def test_scramble_returns_facelet():
    async with in_process_mcp_session() as session:
        out = await session.call("scramble", {"length": 5, "seed": 1})
    assert len(out["facelet"]) == 54
    assert len(out["scramble_moves"].split()) == 5


async def test_solve_hint_returns_string():
    async with in_process_mcp_session() as session:
        s = await session.call("scramble", {"length": 5, "seed": 7})
        out = await session.call("solve_hint", {"facelet": s["facelet"]})
    assert isinstance(out["hint"], str) and out["hint"]


async def test_apply_moves_invalid_returns_error():
    async with in_process_mcp_session() as session:
        out = await session.call("apply_moves", {"facelet": SOLVED.facelet, "moves": "Z9"})
    assert "error" in out


async def test_solve_hint_invalid_returns_error():
    bad = "X" * 54
    async with in_process_mcp_session() as session:
        out = await session.call("solve_hint", {"facelet": bad})
    assert "error" in out
    assert out["facelet"] == bad
