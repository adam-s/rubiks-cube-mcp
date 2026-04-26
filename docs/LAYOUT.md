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

| Package | Purpose | Depends on | Entry point |
| --- | --- | --- | --- |
| `cube` | Pure cube engine (state, moves, scramble, kociemba wrap) | pydantic, kociemba | `from cube import ...` |
| `observe` | JSONL run logger + Prompt / Agent / Model registries (project / session / run hierarchy) | stdlib + pyyaml | `from observe import ...` |
| `mcp_server` | FastMCP server exposing pure cube tools (apply_moves, scramble, solve_hint) | mcp, cube, observe | `python -m mcp_server` |
| `harness` | Agent-driver harness: providers (OpenAI, fake), Claude Code subprocess driver, runner, budget | mcp, cube, observe, openai, pyyaml | `python -m harness` |
| `dashboard` | FastAPI control plane (launch/cancel/sweep), WebSocket Hub, prompts/agents/models CRUD; serves Svelte build | fastapi, observe, cube, harness | `uvicorn dashboard.app:app` |

## Where artifacts live

- **Run logs**: `$RUBIKS_DATA_DIR` if set, else `$XDG_DATA_HOME/rubiks-cube-mcp/`,
  else `~/.local/share/rubiks-cube-mcp/`. Layout:
  `projects/<slug>/sessions/<session_id>/runs/<run_id>.jsonl`.
- **Web build**: `web/build/` (gitignored). The dashboard mounts it at `/`.
- **Caches**: `.pytest_cache/`, `.ruff_cache/`, `.venv/` — all gitignored.

## Adding a new MCP tool

Cube tools are pure transforms today: facelet in, facelet out — no
side effects in the server itself. The harness owns state and observe
writes; the server-side tools log only via the side-channel `Run` if
the parent process passed env vars through.

1. Add the function in `packages/mcp_server/src/mcp_server/tools.py`,
   decorated with `@mcp.tool()`. Take the current facelet as an arg;
   return the new facelet (and any tool-specific output).
2. If side-channel logging is wanted (Claude Code path), call
   `Run.from_env()` and `run.log("tool_call", tool=..., args=..., result_state=...)`
   guarded by a `None` check — return-shape unaffected.
3. Add the new tool name to `harness.runner._FACELET_TOOLS` if its
   first arg is the facelet (so the runner injects the current state).
4. Add a test under `tests/mcp_server/` (round-trip + differential
   against the cube oracle).

## Adding a new harness provider

1. Drop a module under `packages/harness/src/harness/providers/`.
2. Implement the `Provider` Protocol (`async def query(system,
   messages, tools) -> ProviderResponse`).
3. Wire into `harness.__main__` and `dashboard.control.launch()`.
4. Add the model entries to `packages/observe/data/models.yaml` so
   pricing + capabilities are addressable.
5. Tests under `tests/harness/`.

## Adding a new dashboard endpoint

1. Add a route to `packages/dashboard/src/dashboard/api.py` on `router`.
2. Add a typed client function in `web/src/lib/api.ts`.
3. Add a test under `tests/dashboard/test_api.py`.
