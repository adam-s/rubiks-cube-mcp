"""MCP stdio client for the cube tools.

The harness spawns `python -m mcp_server` as a subprocess and talks to it
over stdio using the official `mcp` Python SDK. This module exposes:

- `MCPSession` — async context manager wrapping `stdio_client` + `ClientSession`.
  Provides `tools` (Anthropic-shaped) and `await session.call(name, args)`.
- `mcp_to_anthropic_tools` — pure shape converter.
- `parse_tool_result` — extracts the JSON dict our server returns from the
  MCP tool result content blocks.
"""

from __future__ import annotations

import json
import os
import sys
from contextlib import AsyncExitStack
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def mcp_to_anthropic_tools(mcp_tools: Any) -> list[dict[str, Any]]:
    """Convert `session.list_tools()` result to Anthropic tool-use shape.

    MCP `Tool` objects have `name`, `description`, `inputSchema` (JSON Schema).
    Anthropic tool defs have `name`, `description`, `input_schema`.
    """
    out: list[dict[str, Any]] = []
    for t in mcp_tools.tools:
        out.append(
            {
                "name": t.name,
                "description": t.description or "",
                "input_schema": t.inputSchema or {"type": "object", "properties": {}},
            }
        )
    return out


def parse_tool_result(result: Any) -> dict[str, Any]:
    """Pull the JSON dict our server returns from a CallToolResult.

    FastMCP serializes tool return values to a single TextContent block whose
    `.text` is the JSON-encoded dict. If the server marked the call as an
    error, surface it as `{"error": ...}` so the model can recover instead of
    raising.
    """
    if not result.content:
        if result.isError:
            return {"error": "tool error with no content"}
        return {}
    text_parts: list[str] = []
    for block in result.content:
        text = getattr(block, "text", None)
        if text:
            text_parts.append(text)
    raw = "\n".join(text_parts).strip()
    if not raw:
        return {"error": "tool error"} if result.isError else {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        if result.isError:
            return {"error": raw}
        return {"text": raw}
    if isinstance(parsed, dict):
        if result.isError and "error" not in parsed:
            parsed = {"error": parsed}
        return parsed
    return {"value": parsed, **({"error": "tool error"} if result.isError else {})}


class MCPSession:
    """Async context manager around an MCP stdio subprocess + ClientSession.

    Usage:

        async with MCPSession() as s:
            for t in s.tools: ...
            result = await s.call("get_state", {})
    """

    def __init__(
        self,
        command: str | None = None,
        args: list[str] | None = None,
        env: dict[str, str] | None = None,
    ):
        # Default: spawn the workspace's mcp_server module with the same Python.
        self._params = StdioServerParameters(
            command=command or sys.executable,
            args=args if args is not None else ["-m", "mcp_server"],
            env=env if env is not None else dict(os.environ),
        )
        self._stack: AsyncExitStack | None = None
        self.session: ClientSession | None = None
        self.tools: list[dict[str, Any]] = []

    async def __aenter__(self) -> MCPSession:
        self._stack = AsyncExitStack()
        # Pipe server stderr to our stderr so FastMCP logs are visible during
        # development. Tests can redirect via subprocess env if needed.
        read, write = await self._stack.enter_async_context(stdio_client(self._params))
        self.session = await self._stack.enter_async_context(ClientSession(read, write))
        await self.session.initialize()
        listing = await self.session.list_tools()
        self.tools = mcp_to_anthropic_tools(listing)
        return self

    async def __aexit__(self, *exc: Any) -> None:
        stack = self._stack
        self._stack = None
        self.session = None
        if stack is not None:
            await stack.aclose()

    async def call(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        if self.session is None:
            raise RuntimeError("MCPSession used outside `async with` block")
        result = await self.session.call_tool(name, args or {})
        return parse_tool_result(result)


class _InProcessMCPSession:
    """Same surface as MCPSession but talks to the cube MCP server in-process.

    Avoids the subprocess hop for fake-provider runs launched from the
    dashboard, where the cost of spawning a new Python interpreter per
    sweep entry would dominate.
    """

    def __init__(self) -> None:
        self._stack: AsyncExitStack | None = None
        self.session: Any = None
        self.tools: list[dict[str, Any]] = []

    async def __aenter__(self) -> "_InProcessMCPSession":
        from mcp.shared.memory import create_connected_server_and_client_session
        from mcp_server.tools import mcp as cube_mcp

        self._stack = AsyncExitStack()
        self.session = await self._stack.enter_async_context(
            create_connected_server_and_client_session(cube_mcp._mcp_server)
        )
        await self.session.initialize()
        listing = await self.session.list_tools()
        self.tools = mcp_to_anthropic_tools(listing)
        return self

    async def __aexit__(self, *exc: Any) -> None:
        stack = self._stack
        self._stack = None
        self.session = None
        if stack is not None:
            await stack.aclose()

    async def call(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        result = await self.session.call_tool(name, args or {})
        return parse_tool_result(result)


def in_process_session() -> "_InProcessMCPSession":
    return _InProcessMCPSession()


__all__ = [
    "MCPSession",
    "in_process_session",
    "mcp_to_anthropic_tools",
    "parse_tool_result",
]
