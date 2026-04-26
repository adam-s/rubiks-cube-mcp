# Layout

Single source of truth. If something here disagrees with another doc, this
file wins.

## Top-level dirs

| Dir         | Purpose                                                  | Owner pkg(s) |
|-------------|----------------------------------------------------------|--------------|
| `packages/` | Python source (uv workspace members)                     | all          |
| `web/`      | Svelte 5 dashboard frontend [^1]                         | dashboard    |
| `tests/`    | Pytest suites, mirroring package names                   | all          |
| `docs/`     | Architecture, MVP framing, conventions                   | —            |
| `data/`     | Gitignored. Real runs live in `$XDG_DATA_HOME`.          | observe      |

[^1]: JS lives outside `packages/` because uv workspaces only recognize Python members and the field has converged on top-level-by-language for Python+JS monorepos. See [monorepo-patterns.md](monorepo-patterns.md).

## Workspace packages

| Package      | Purpose                                       | Depends on            | Entry point                          |
|--------------|-----------------------------------------------|-----------------------|--------------------------------------|
| `cube`       | Pure cube engine (state, moves, scramble, kociemba wrap) | pydantic, kociemba | `from cube import ...`               |
| `observe`    | JSONL run logger (project / session / run hierarchy)     | stdlib only         | `from observe import ...`            |
| `mcp_server` | FastMCP server exposing cube tools to agents             | mcp, cube, observe  | `python -m mcp_server`               |
| `harness`    | Stub. Future agent-driver harness.                       | —                   | (none)                               |
| `dashboard`  | FastAPI backend + cube SVG renderer; serves Svelte build | fastapi, observe, cube | `uvicorn dashboard.app:app`       |

## Where artifacts live

- **Run logs**: `$RUBIKS_DATA_DIR` if set, else `$XDG_DATA_HOME/rubiks-cube-mcp/`,
  else `~/.local/share/rubiks-cube-mcp/`. Layout:
  `projects/<slug>/sessions/<session_id>/runs/<run_id>.jsonl`.
- **Web build**: `web/build/` (gitignored). The dashboard mounts it at `/`.
- **Caches**: `.pytest_cache/`, `.ruff_cache/`, `.venv/` — all gitignored.

## Adding a new MCP tool

1. Add the function in `packages/mcp_server/src/mcp_server/tools.py`,
   decorated with `@mcp.tool()`.
2. Log via `observe.log_event(rid, "tool_call", tool=..., args=..., result_state=...)`.
3. Add a test under `tests/mcp_server/` (or extend `tests/e2e/test_smoke.py`).

## Adding a new dashboard endpoint

1. Add a route to `packages/dashboard/src/dashboard/api.py` on `router`.
2. Add a typed client function in `web/src/lib/api.ts`.
3. Add a test under `tests/dashboard/test_api.py`.

## Adding a new provider for the harness

Drop a module under `packages/harness/src/harness/providers/`. Until the
harness is implemented, providers are not wired into anything.
