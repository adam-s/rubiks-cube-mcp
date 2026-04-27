# MVP

A "watch-and-learn" research tool: an agent (via MCP) attempts to manipulate a Rubik's cube; you watch in the browser to see where the agent goes wrong. Single-user, local, file-backed.

## What's in

Five uv workspace packages under `packages/` (see [`LAYOUT.md`](../architecture/LAYOUT.md) for the table):

- `cube` — `CubeState` (Pydantic, 54-char URFDLB), the 18 face turns as facelet permutations, scramble/solve helpers (kociemba). Split into `state.py`, `moves.py`, `scramble.py`, `solver.py`.
- `observe` — JSONL run logger with a `project / session / run` hierarchy under `$XDG_DATA_HOME/rubiks-cube-mcp/`. `start_session`, `start_run`, `log_event`, `end_run`, plus a contextvar so MCP tools pick up the active run implicitly.
- `mcp_server` — FastMCP server. Tools: `start_run`, `get_state`, `apply_moves`, `scramble`, `reset`, `solve_hint`, `end_run`. Per-run cube state in a module dict.
- `dashboard` — FastAPI app with project/session/run-shaped endpoints, plus the SVG `viz` renderer; static-mounts `web/build/`.
- `harness` — stub.

Plus a small Svelte 5 frontend at `web/` (SvelteKit, `adapter-static`, no Tailwind) that lists runs, polls a run's events every second, and re-renders the cube via `CubeNet.svelte`.

## Deferred layers

Each item below has a doc describing the destination. Add when the trigger fires, not before.

| Deferred concept                  | Trigger to add                                         | Destination doc                                      |
|-----------------------------------|--------------------------------------------------------|------------------------------------------------------|
| OTel ingest / OTLP receiver       | More than one client emits cube-tool events            | [`future-scale.md`](../architecture/future-scale.md) |
| SQLite read layer                 | Runs > 1000, OR cross-run analytics needed             | [`future-scale.md`](../architecture/future-scale.md) |
| `import-linter` boundaries        | More than one developer, OR package count > 5          | [`future-scale.md`](../architecture/future-scale.md) |
| Experiments + prompts as entities | Running comparison studies across runs                 | [`future-scale.md`](../architecture/future-scale.md) |
| Red-team subagents                | Shipping the cube to other researchers                 | [`future-scale.md`](../architecture/future-scale.md) |
| Multi-tenant / auth               | Anyone other than the project owner can hit the viewer | [`future-scale.md`](../architecture/future-scale.md) |

## Upgrade path

Each deferred layer has a doc describing the destination. When a trigger fires, port that layer in incrementally — don't pre-build. The MVP is intentionally a small target so a port doesn't require rewriting the world.

## How to run

Two terminals (dev mode):

```
make mcp        # FastMCP stdio server (drive from Claude Desktop or a script)
make serve      # FastAPI viewer at http://localhost:8000
make dev-web    # Svelte vite dev server at http://localhost:5173, proxies /api -> :8000
```

Single process (after `make build-web`):

```
make build-web
make serve      # serves the API and the built Svelte bundle from one origin
```

Tests:

```
make test        # pytest
make check       # ruff + format check
npm --prefix web test
```
