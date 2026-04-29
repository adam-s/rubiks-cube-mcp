"""mcp_control — FastMCP server wrapping the dashboard HTTP API as tools.

This is a *control* MCP server (sibling to `mcp_server`, the cube-tools
server). It lets any MCP-aware chat LLM (Claude Code, Claude Desktop,
Cursor, Continue, ...) drive the running dashboard via named tool
calls instead of constructing curl commands.

Two tool families:

- **Resource tools** (`list_*`, `create_*`, `launch_run`, `wait_run`,
  `get_summary`, ...) wrap the dashboard's HTTP API on
  `RUBIKS_DASHBOARD_URL` (default http://127.0.0.1:8000).
- **Player-piano tools** (`ui_navigate_to_run`, `ui_set_view_mode`,
  ...) publish UI commands over `POST /api/ui/command`. Every open
  dashboard tab follows along, applying them through the existing
  `ui` setter cascade. Toggleable in the UI by the user.

The dashboard must be running with `RUBIKS_DASHBOARD_ALLOW_LAUNCH=1`
(same gate as the rest of the mutating API).
"""

from mcp_control.tools import mcp

__all__ = ["mcp"]
