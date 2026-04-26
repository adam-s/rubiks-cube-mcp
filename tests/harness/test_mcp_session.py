"""Spawns the real `python -m mcp_server` stdio subprocess via MCPSession.

Slower than the in-process tests but verifies the actual transport boundary
the harness uses in production.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from harness.tools import MCPSession, mcp_to_anthropic_tools, parse_tool_result

pytestmark = pytest.mark.anyio


_SOLVED = "U" * 9 + "R" * 9 + "F" * 9 + "D" * 9 + "L" * 9 + "B" * 9


async def test_subprocess_session_lists_tools(isolated_data_dir: Path):
    env = {**os.environ, "RUBIKS_DATA_DIR": str(isolated_data_dir)}
    async with MCPSession(command=sys.executable, args=["-m", "mcp_server"], env=env) as session:
        names = {t["name"] for t in session.tools}
        assert names == {"apply_moves", "scramble", "solve_hint"}


async def test_subprocess_session_round_trip(isolated_data_dir: Path):
    env = {**os.environ, "RUBIKS_DATA_DIR": str(isolated_data_dir)}
    async with MCPSession(command=sys.executable, args=["-m", "mcp_server"], env=env) as session:
        applied = await session.call("apply_moves", {"facelet": _SOLVED, "moves": "R U R' U'"})
        assert applied["is_solved"] is False
        # Six sexies returns to solved.
        facelet = _SOLVED
        for _ in range(6):
            r = await session.call("apply_moves", {"facelet": facelet, "moves": "R U R' U'"})
            facelet = r["facelet"]
        assert facelet == _SOLVED


def test_parse_tool_result_dict():
    class _Block:
        def __init__(self, text):
            self.text = text

    class _R:
        def __init__(self, content, is_error=False):
            self.content = content
            self.isError = is_error

    parsed = parse_tool_result(_R([_Block('{"facelet":"abc","is_solved":true}')]))
    assert parsed == {"facelet": "abc", "is_solved": True}


def test_parse_tool_result_error_passthrough():
    class _Block:
        def __init__(self, text):
            self.text = text

    class _R:
        def __init__(self, content, is_error):
            self.content = content
            self.isError = is_error

    parsed = parse_tool_result(_R([_Block("boom")], True))
    assert parsed == {"error": "boom"}


def test_parse_tool_result_empty():
    class _R:
        content: list = []
        isError = False

    assert parse_tool_result(_R()) == {}


def test_mcp_to_anthropic_tools_shape():
    class _T:
        def __init__(self, name, desc, schema):
            self.name = name
            self.description = desc
            self.inputSchema = schema

    class _L:
        def __init__(self, tools):
            self.tools = tools

    listing = _L(
        [
            _T("apply_moves", "apply", {"type": "object", "properties": {"moves": {}}}),
            _T("get_state", None, None),
        ]
    )
    out = mcp_to_anthropic_tools(listing)
    assert out[0] == {
        "name": "apply_moves",
        "description": "apply",
        "input_schema": {"type": "object", "properties": {"moves": {}}},
    }
    assert out[1]["description"] == ""
    assert out[1]["input_schema"] == {"type": "object", "properties": {}}
