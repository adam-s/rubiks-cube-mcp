# Project architecture

How `rubiks-cube-mcp` is laid out, where data flows, and the
defensive rules that catch the easy-to-miss mistakes.

For visual / UI conventions, see [design-language.md](./design-language.md).
For where state lives (env vars, workspace.json, asset stores, runes,
localStorage, URL), see [state-and-config.md](./state-and-config.md).
For HTTP-API recipes, see the
[dashboard-api](../skills/dashboard-api/SKILL.md) skill.
For driving the dashboard from a chat LLM, see the
[mcp-control](../skills/mcp-control/SKILL.md) skill.

---

## Packages

`rubiks-cube-mcp` is a uv workspace of small Python packages plus a
SvelteKit dashboard. Each package has a single, sharp responsibility.

| Package        | Role                                                                                          |
|----------------|------------------------------------------------------------------------------------------------|
| `cube`         | The cube engine — state, moves, solver wrapper. Pure Python, no I/O.                          |
| `mcp_server`   | FastMCP server exposing `apply_moves`, `scramble`, `solve_hint` over stdio. **Cube tools the agent uses during a run.** |
| `mcp_control`  | FastMCP server wrapping the dashboard HTTP API + a "player-piano" UI command channel as native MCP tools. **How a chat LLM drives the system.** |
| `harness`      | Owns runs. Threads cube state through tool calls, writes JSONL events to `observe`.            |
| `observe`      | Append-only JSONL store under `$RUBIKS_DATA_DIR` (default `~/.local/share/rubiks-cube-mcp/`). |
| `dashboard`    | FastAPI + WebSocket on `:8000`, serves the static Svelte build at `web/build/`.               |
| `web/`         | SvelteKit dashboard frontend.                                                                  |

The dashboard's HTTP API is the **control plane** — every entity
(workspace / prompt / agent / run / loop) is created, listed, and
deleted through it. The MCP server is what an agent *calls* during
a run; it doesn't manage runs itself.

---

## Data flow at a glance

```
       chat LLM (Claude Code, Cursor, …)
                  │
                  │  MCP tool calls
                  ▼
            ┌─────────────┐       HTTP        ┌──────────────────┐
            │ mcp_control │ ─────────────────▶│ dashboard :8000  │
            └─────────────┘                   └────────┬─────────┘
                                                       │ launches
                                                       ▼
                                              ┌─────────────────┐
                                              │ harness (run)   │
                                              └────────┬────────┘
                                                       │ stdio
                                                       ▼
                                              ┌─────────────────┐
                                              │ mcp_server      │ ── apply_moves / scramble / solve_hint
                                              └─────────────────┘
                                                       │
                                              writes JSONL events
                                                       ▼
                                              ┌─────────────────┐
                                              │ observe / fs    │ $RUBIKS_DATA_DIR
                                              └─────────────────┘
                                                       ▲
                                                       │ tail -f
                                              ┌─────────────────┐
                                              │ debug.jsonl     │ — single timeline
                                              └─────────────────┘
                                                       ▲
                                                       │ logs from web client too
                                              ┌─────────────────┐
                                              │ web (SvelteKit) │ ── browser, fed by /ws WebSockets
                                              └─────────────────┘
```

Two threads converge in `debug.jsonl`: backend Python emits via
`from observe import log, log_err`; frontend TS emits via `import { log
} from "$lib/debug"` (POSTed to the dashboard, fanned into the same
file). One `tail -f` interleaves both by timestamp.

---

## Bringing the system up

Three commands cover most setups:

```sh
uv sync                 # one-time
make build-web          # builds the Svelte bundle once
make serve              # uvicorn dashboard.app:app on :8000
                        # (sets RUBIKS_DASHBOARD_ALLOW_LAUNCH=1 internally)
```

For dev work on the frontend, swap `make build-web` for `make
dev-web` — that runs Vite on `:5173` and hot-reloads. The dashboard
backend on `:8000` still serves the API; the dev frontend talks to
it.

The `mcp_server` and `mcp_control` packages are not daemons — they're
stdio MCP processes that the harness (or a chat client) spawns on
demand. `make mcp` exists for sanity-checks but exits immediately
without a connected client; that's expected.

---

## Hard rules (defensive)

These mistakes are easy to make and harm the user's environment:

### Don't leave probe workspaces behind

Any test / probe that mints a workspace via API should `DELETE` it
on success — `try ... finally` in your script. Failing tests can
leave workspaces for later inspection, but mark them with a
recognizable prefix (`probe-`, `journey-`) so a `xargs DELETE` sweep
is safe.

### Don't write to `$RUBIKS_DATA_DIR/debug.jsonl` from a probe loop

The file is shared with the running dashboard; flooding it costs the
user's diagnostic context. If your probe needs its own log, write to
`/tmp/`.

### Don't introduce a parallel state path in the frontend

The UI source of truth lives in `web/src/lib/stores/ui.svelte.ts`.
Cross-component selection (active prompt, active agent, focused run)
is already on store fields — read them, don't proxy through
`focused`.

### Don't mock the database / observe in tests

The harness's tool-state threading has subtle bugs that only show up
in subprocess + real observe paths; mocked tests have shipped wrong
behavior more than once. Hit a real `observe.start_run` against a
`tmp_path` data dir.

### Don't skip git hooks

`--no-verify` etc. unless explicitly asked. If a hook fails, fix the
underlying issue, then create a new commit (don't `--amend` after a
hook failure — it edits the previous, unrelated commit).

---

## When something doesn't work

1. **The debug timeline is the first stop.**
   `tail -f $RUBIKS_DATA_DIR/debug.jsonl` while reproducing. Filter
   with `jq -c 'select(.loc | startswith("dashboard."))'` etc. Both
   browser and server lines flow into this single file.
2. **The Python server log** lives at `/tmp/rubiks-dashboard.log`
   when started via the journey scripts; otherwise wherever the user
   pointed uvicorn's stdout.
3. **`/runs/{id}/summary` is sometimes 404 right after launch** —
   `POST /runs` returns the run id before the harness has flushed
   `run_start` to JSONL. Retry briefly (the dashboard frontend uses
   a ~1.5 s exponential budget; mirror that pattern).
4. **`make test`** runs the Python suite; **`cd web && pnpm test`**
   runs Vitest; **`web/scripts/probe.mjs`** drives Playwright against
   a running dashboard, with **`web/scripts/_steps/`** holding the
   journey configs / scratch artifacts the probe consumes and writes.
5. **WebSocket events not arriving?** Make sure the client is
   subscribed to the right scope — workspace-level for CRUD events,
   session-level for per-run streams. See the `dashboard-api` skill
   for the topic list.

---

## Conventions for files you create

For project-wide conventions (don't use "kill", default to lighter,
match existing vocabulary, don't theorize, verify what you changed),
see [.claude/CLAUDE.md](../CLAUDE.md). Project-specific addenda:

- **Comments** only when the *why* is non-obvious. Don't restate the
  *what*. No multi-paragraph docstrings on functions where the name +
  signature already say it.
- **No emoji** in code, comments, or commit messages unless explicitly
  asked.
- **No CLAUDE.md / README.md edits without being asked.** These are
  user-curated.
- **One commit per logical change.** If a hook fails, fix the cause
  and create a *new* commit — never `--amend` after a hook failure.

---

## When the architecture changes

If the project gains a new control plane (say, a separate management
MCP server), add it under "Packages" with its responsibility line —
don't bury it in a sibling doc. Skills that reference packages
(`dashboard-api`, `mcp-control`) should also be updated to point at
the new surface.
