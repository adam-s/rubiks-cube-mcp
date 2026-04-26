"""Harness test fixtures: in-process MCP session adapter + anyio asyncio backend.

We exercise the real `mcp_server` tools through the official in-process
MCP transport (`create_connected_server_and_client_session`), so runner +
provider tests get the actual `list_tools` / `call_tool` round-trip without
spawning a subprocess. The adapter exposes the same `tools` + `call`
surface as `harness.tools.MCPSession`, so the runner can't tell the
difference.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any

import pytest


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class InProcessSession:
    """Quacks like `harness.tools.MCPSession` for tests."""

    def __init__(self, session: Any, tools: list[dict[str, Any]]):
        self.session = session
        self.tools = tools

    async def call(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        from harness.tools import parse_tool_result

        result = await self.session.call_tool(name, args or {})
        return parse_tool_result(result)


@asynccontextmanager
async def in_process_mcp_session():
    from harness.tools import mcp_to_anthropic_tools
    from mcp.shared.memory import create_connected_server_and_client_session
    from mcp_server.tools import mcp as cube_mcp

    async with create_connected_server_and_client_session(cube_mcp._mcp_server) as session:
        await session.initialize()
        listing = await session.list_tools()
        yield InProcessSession(session, mcp_to_anthropic_tools(listing))
