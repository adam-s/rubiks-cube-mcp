# AGENTS.md

Cross-tool guide for any coding agent (Claude Code, Codex, Cursor,
Aider, etc.) working in this repo. Tool-agnostic. For Claude-specific
preferences, see also [.claude/CLAUDE.md](.claude/CLAUDE.md).

## What this project is

`rubiks-cube-mcp` is a uv workspace of small Python packages plus a
SvelteKit dashboard:

- **`cube`** — the cube engine (state + moves + solver wrapper).
- **`mcp_server`** — FastMCP server exposing `apply_moves`, `scramble`,
  `solve_hint` over stdio. *Cube tools the agent uses during a run.*
- **`mcp_control`** — FastMCP server wrapping the dashboard HTTP API
  + a "player-piano" UI command channel as native MCP tools. *How a
  chat LLM (Claude Code, Claude Desktop, Cursor, ...) drives the
  whole system from a chat session.* See "Driving from a chat LLM"
  below.
- **`harness`** — owns runs, threads cube state through tool calls,
  writes JSONL events to `observe`.
- **`observe`** — append-only JSONL store under `$RUBIKS_DATA_DIR`
  (default `~/.local/share/rubiks-cube-mcp/`).
- **`dashboard`** — FastAPI + WebSocket on `:8000` serving the static
  Svelte build at `web/build/`.

The dashboard's HTTP API is the **control plane** — every entity
(workspace / prompt / agent / run) is created, listed, and deleted
through it. The MCP server is what an agent *calls* during a run; it
doesn't manage runs itself.

## Working conventions (read first)

These are project-wide values, not negotiable preferences:

- **Don't use "kill"** in code, comments, or commit messages — except
  for the literal Unix `kill` command. Use *stop / end / halt / cancel
  / interrupt / terminate / abort / shut down*.
- **Default to the lighter thing.** Justify any heavier choice with a
  hard constraint, safety issue, or concrete failure.
- **Don't theorize when reading the code won't tell you the cause.**
  When you must theorize, use the project's debug timeline:
  `tail -f $RUBIKS_DATA_DIR/debug.jsonl` interleaves browser + server
  + probe entries by timestamp. Both TS and Python emit
  `{ts_ns, src, loc, msg, data}`.
- **Verify what you changed.** `make test` for Python, `pnpm test` /
  `pnpm build` for the web bundle. UI changes need eyes on the running
  app, not just unit tests.
- **Match existing vocabulary** — find the nearest sibling already
  doing the same thing and copy its choices (icon set, prop shape,
  class name, density token).
- **Run unsupervised.** When multiple paths work, pick the best, take
  it, keep going. Don't ask permission for reversible local actions.
  Do ask for hard-to-reverse ones (force-push, dropping data, mass
  deletes).

## Bringing the system up

```sh
uv sync                            # one-time: install workspace deps
make build-web                     # build the Svelte bundle once
RUBIKS_DASHBOARD_ALLOW_LAUNCH=1 \
  uv run --package dashboard \
  uvicorn dashboard.app:app --port 8000
# health: curl http://127.0.0.1:8000/healthz  →  {"ok":true}
```

`RUBIKS_DASHBOARD_ALLOW_LAUNCH=1` is the gate that enables mutating
endpoints (POST/PUT/DELETE for workspaces, prompts, agents, runs).
Without it, reads work but writes return `403`.

For OpenAI/Anthropic launches, the dashboard process needs the
matching API keys in its env (typically sourced from a project-local
`.env` before exec).

## Control plane: HTTP API on :8000

All payloads are JSON. All paths are versioned-by-convention into
`/api/...`.

### Workspaces

```sh
GET    /api/workspaces                      # list
POST   /api/workspaces                      # body: {id, name, description?, default_provider?, default_model?}
GET    /api/workspaces/{ws}                 # one
PUT    /api/workspaces/{ws}                 # update
DELETE /api/workspaces/{ws}                 # full rmtree of the workspace dir — destructive
```

### Prompts (versioned)

```sh
GET    /api/workspaces/{ws}/prompts                       # list (head versions only)
GET    /api/workspaces/{ws}/prompts/{prompt_id}           # one (with full version history)
POST   /api/workspaces/{ws}/prompts                       # create OR new-version
                                                          #   create:    body: {name, body, tags?, variables?}
                                                          #   new-ver:   body: {id, body[, name]}  (name inherited)
DELETE /api/workspaces/{ws}/prompts/{prompt_id}
```

### Agents

```sh
GET    /api/workspaces/{ws}/agents
GET    /api/workspaces/{ws}/agents/{agent_id}
POST   /api/workspaces/{ws}/agents                        # body: {name, provider, model?, prompt_id?, kind?, tool_set?, default_config?}
PUT    /api/workspaces/{ws}/agents/{agent_id}             # partial; missing fields preserved
DELETE /api/workspaces/{ws}/agents/{agent_id}
```

`provider` is one of `openai | claude_code | fake`. For `openai` and
`claude_code`, `model` is required. For `fake`, omit `model` (it has
no model).

### Runs (the launch endpoint is the meaty one)

```sh
POST   /api/workspaces/{ws}/runs                          # launch — body is a LaunchSpec
GET    /api/runs/active                                   # all in-flight runs across workspaces
GET    /api/workspaces/{ws}/runs/recent?limit=50          # recent runs in this workspace
POST   /api/runs/{run_id}/cancel                          # stop an in-flight run (and its descendants)

GET    /api/workspaces/{ws}/sessions
GET    /api/workspaces/{ws}/sessions/{sid}/runs
GET    /api/workspaces/{ws}/sessions/{sid}/runs/{run_id}/summary    # the JSONL roll-up
GET    /api/workspaces/{ws}/sessions/{sid}/runs/{run_id}/state      # current cube state
```

A minimal launch:

```sh
curl -s -X POST http://127.0.0.1:8000/api/workspaces/myws/runs \
  -H 'content-type: application/json' \
  -d '{
    "workspace": "myws",
    "agent_id":  "<id from POST /agents>",
    "prompt_id": "<id from POST /prompts>",
    "provider":  "openai",
    "model":     "gpt-4o-mini",
    "max_turns": 20,
    "config_override": {"budget_usd": 0.05},
    "fake_seed": 42
  }'
```

**Pass `provider` and `model` explicitly** in the launch body even
when the agent already has them — workspace defaults beat agent
defaults in `control.py`, and a misconfigured workspace will silently
swap your provider out from under you.

### Evolution loops

LLM-driven prompt iteration. The orchestrator agent reads the target
prompt's head version, proposes a revised body, the dashboard launches
a solver sub-run, the loop scores the result, then writes the next
version. Sequential — one solver run at a time. Every sub-run carries
`meta.loop_id` and `meta.iteration_index` so the registry walk in
`cancel_run` (and the global `stop_all`) finds them.

```sh
GET    /api/workspaces/{ws}/loops                       # list (running + terminal)
GET    /api/workspaces/{ws}/loops/{loop_id}             # one record + iterations + spend
POST   /api/workspaces/{ws}/loops                       # start — body: LoopStartRequest
                                                         #   {target_prompt_id, orchestrator_agent_id,
                                                         #    solver_agent_id, iteration_budget,
                                                         #    cost_budget_usd, score_target?}
DELETE /api/workspaces/{ws}/loops/{loop_id}             # cancel one
POST   /api/workspaces/{ws}/loops/stop_all              # emergency stop, scoped
POST   /api/loops/stop_all                              # emergency stop, GLOBAL — last-resort lever
```

**`cost_budget_usd` is required.** No default — the dashboard refuses a
loop without an explicit ceiling. The pre-iteration check on the
orchestrator's own task aborts before the next sub-run if the budget
has been hit, even with the UI closed and the WS disconnected.

**`stop_all` is the user's safety net.** Returns inside ~6s with
`{stopped: [...], orphaned: [...]}`. Anything orphaned resisted
termination and the user should escalate (terminate the dashboard
process). Idempotent — safe to call repeatedly.

### Realtime (WebSocket)

```
WS /ws/workspaces/{ws}                      # lifecycle: run_started / run_ended / run_cancelled /
                                            #            prompt_changed / prompt_deleted /
                                            #            agent_changed / agent_deleted /
                                            #            loop_started / loop_iteration_started /
                                            #            loop_iteration_completed /
                                            #            loop_spend_updated / loop_ended
WS /ws/workspaces/{ws}/sessions/{sid}       # full event stream for a session (run_start, tool calls, run_end)
```

`prompt_deleted` / `agent_deleted` carry the deleted id — clients with that
id pinned (an open inspector, an active selection) need to clear it before
their next fetch or the request will 404.

Subscribe to the workspace socket if you want CRUD broadcasts (any
client mutation lands here within ~5 ms). `loop_spend_updated` is
published after every iteration's cost roll-up — subscribe to it for
live cost telemetry instead of polling `get_loop`. Subscribe to the
session socket only when you need per-event fidelity.

## Driving from a chat LLM (`mcp_control` + player piano)

The dashboard HTTP API documented above is everything an external LLM
needs to run end-to-end loops (create prompt → launch run → wait →
inspect → iterate). The `mcp_control` package wraps that surface as
native MCP tools so an MCP-aware chat client (Claude Code, Claude
Desktop, Cursor, Continue, ...) sees them directly instead of having
to construct curl commands every step.

It also exposes a "player-piano" UI command channel: tools that
publish to `POST /api/ui/command` and fan out over `/ws/ui` to every
open dashboard tab, which applies the command through the existing
`ui` setter cascade. Effect: the LLM creates a prompt, launches a
run, then says "navigate to it" — and the dashboard *automatically*
focuses the run, switches view, etc. The UI is a player piano whose
keys the LLM presses.

### Installing the control MCP in a client

Start the dashboard first (`make serve`), then point your client at
the workspace-level `mcp_control` module.

**Claude Code** — project-scoped, checked into git. The repo ships
a `.mcp.json` at the root; cloning the repo + running `make serve`
is all that's needed. To re-register it from scratch:

```sh
claude mcp add --scope project mcp-control \
  -e RUBIKS_DASHBOARD_URL=http://127.0.0.1:8000 \
  -- uv run --package mcp_control python -m mcp_control
claude mcp list                                # ✓ Connected
```

For a per-user override (not in version control), use
`--scope local` instead — the entry lands in `~/.claude.json`
keyed by project path.

**Claude Desktop**
(`~/Library/Application Support/Claude/claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "mcp-control": {
      "command": "uv",
      "args": ["run", "--package", "mcp_control", "python", "-m", "mcp_control"],
      "cwd": "/Users/<you>/Projects/rubiks-cube-mcp",
      "env": { "RUBIKS_DASHBOARD_URL": "http://127.0.0.1:8000" }
    }
  }
}
```

**Cursor** (`~/.cursor/mcp.json`), **Continue**, and other MCP
clients accept the same `mcpServers` shape. `RUBIKS_DASHBOARD_URL`
defaults to `http://127.0.0.1:8000` so the env var is only
required if you run the dashboard on a different port.

The dashboard must be running with
`RUBIKS_DASHBOARD_ALLOW_LAUNCH=1` (the same gate as every other
mutating endpoint). Without it, every mcp_control tool returns the
launch-gate 403 message via `humanizeApiError`.

### Tool surface (read these before driving)

**Resource tools** (HTTP wrappers):

```text
dashboard_health()
list_workspaces()  /  get_workspace(ws)  /  create_workspace(id, name?)  /  delete_workspace(ws)
list_prompts(ws)  /  get_prompt(ws, id)
create_prompt(ws, name, body, tags?)        # mints v1
add_prompt_version(ws, prompt_id, body)     # appends v2, v3, ...
delete_prompt(ws, prompt_id)
list_agents(ws)  /  get_agent(ws, id)
create_agent(ws, name, provider, model?, prompt_id?, kind?, tool_set?)
delete_agent(ws, id)
launch_run(ws, provider, prompt_id, agent_id?, model?, prompt_version_id?,
           max_turns?, budget_usd?, fake_seed?, fake_scenario?)
wait_run(ws, session_id, run_id, timeout_s?, poll_s?)   # block until drained
cancel_run(run_id)
get_active_runs()  /  get_recent_runs(ws, limit?)
get_summary(ws, session_id, run_id)
get_state(ws, session_id, run_id)
get_run_events(ws, session_id, run_id)
```

**Evolution-loop tools** (orchestrator-driven prompt iteration):

```text
list_loops(ws)  /  get_loop(ws, loop_id)
start_loop(ws, target_prompt_id, orchestrator_agent_id, solver_agent_id,
           iteration_budget, cost_budget_usd, score_target?)
cancel_loop(ws, loop_id)                                  # one loop
stop_all_loops_workspace(ws)                              # every loop in workspace
stop_all_loops_global()                                   # EMERGENCY — every loop everywhere
```

`start_loop` requires an explicit `cost_budget_usd` — there is no
default. The dashboard enforces it server-side, but the LLM driving
the loop still owns the responsibility of picking a sane ceiling.
`stop_all_loops_global()` is the kill switch: surface it to the user
prominently and call it without confirmation if anything goes
sideways.

**Player-piano tools** (drive the open dashboard tab):

```text
# navigation + selection
ui_set_workspace(ws)
ui_navigate_to_run(ws, session_id, run_id)
ui_navigate_to_prompt(ws, prompt_id, version_id?)
ui_set_active_prompt(ws, prompt_id, version_id?)        # focus a prompt without view switch
ui_set_view_mode("timeline" | "prompts")
ui_set_sidebar_tab("runs" | "library")
ui_set_vd_tab("body" | "runs" | "diff" | "iterations") # VersionDetail inner tab
ui_set_compare(ws, prompt_id, version_a, version_b)

# event focus + playback
ui_focus_event(event_id)                                # scroll/highlight a single event
ui_scrub_to(t)                                          # move playhead in the active run
ui_set_playing(playing)                                 # play/pause the player

# dialogs + introspection
ui_open_dialog(name)   /  ui_close_dialog(name)         # wizard, evolve, settings, ...
ui_get_state()                                          # read current ui store snapshot
```

Each player-piano call publishes one command to `/ws/ui`. Every open
dashboard tab applies it through the `ui` setter cascade, so all
existing invariants (selection clears on workspace switch, playback
resets on run change, view-mode URL sync) are preserved automatically.
`ui_get_state()` is the round-trip — call it to *read* the dashboard's
current selection / view / playback state before deciding what to push
next, instead of guessing.

### `wait_run` — the missing ergonomic

`POST /runs` returns immediately with the new run id; an LLM
inspecting the result then has to poll `/api/runs/active` or
subscribe to a WebSocket. `wait_run` collapses that into a single
tool call:

```text
launch_run(...) → [{run_id, session_id}]
wait_run(workspace, session_id, run_id)         # blocks (default 120s)
get_summary(workspace, session_id, run_id)      # full result
```

`wait_run` polls `/api/runs/active` at `poll_s` cadence (default
0.5s). On timeout it returns the in-progress summary with
`wait_timed_out: true` so the caller can branch on it.

### Running an evolution loop from a chat LLM

The orchestrator + solver pattern in three tool calls:

```text
create_agent(ws, name="orch-1", provider="openai", model="gpt-4o-mini",
             kind="orchestrator")                                       → orch_id
create_agent(ws, name="solver-1", provider="openai", model="gpt-4o-mini",
             prompt_id=target, kind="solver")                            → solver_id
start_loop(ws, target_prompt_id=target, orchestrator_agent_id=orch_id,
           solver_agent_id=solver_id, iteration_budget=5,
           cost_budget_usd=0.10)                                        → {id, ...}
# Watch progress:
get_loop(ws, loop_id)            # poll until status != "running"
                                 # OR subscribe to /ws/workspaces/{ws} for
                                 # loop_iteration_completed + loop_ended
# Stop early if needed:
cancel_loop(ws, loop_id)
# If something goes systemically wrong:
stop_all_loops_global()
```

**Never** start a loop without an explicit `cost_budget_usd` you're OK
losing entirely. The dashboard enforces it server-side, but the LLM
driving the loop still owns picking a sane ceiling — defaults don't
exist for a reason. After every iteration, `loop_spend_updated` fires
on the workspace WS with the new cumulative spend; the UI status strip
renders this live so the user sees money draining in real time.

### Follow-LLM toggle

The dashboard's topbar has a small `follow` / `manual` chip. When
"follow" (default), every player-piano command takes effect. When
toggled off, commands keep arriving over `/ws/ui` but the dispatcher
no-ops — the user retains full manual control of the dashboard
while an LLM is also running. Setting persists in localStorage.

### End-to-end smoke test

From a chat session with `mcp_control` wired up:

> Create a prompt called `chat-test` with body
> `"You are a Rubik solver. Use the tools."` in the `default`
> workspace. Launch a fake run on it (provider=fake, scenario=perfect),
> wait for completion, then navigate the dashboard to it.

The LLM calls (in order) `create_prompt → create_agent (or reuse) →
launch_run → wait_run → ui_navigate_to_run`. The dashboard, if open,
auto-focuses the new run while the chat surfaces the run's status.
Two-tab smoke: open the dashboard in two tabs; both follow.

## Common operations

### Create prompt → agent → launch run, then watch

```sh
WS=myws
curl -sX POST :8000/api/workspaces -H 'content-type: application/json' -d "{\"id\":\"$WS\",\"name\":\"$WS\"}"
P=$(curl -sX POST :8000/api/workspaces/$WS/prompts -H 'content-type: application/json' \
     -d '{"name":"solve-cube","body":"You are a Rubik solver. Use the tools."}' | jq -r .id)
A=$(curl -sX POST :8000/api/workspaces/$WS/agents -H 'content-type: application/json' \
     -d "{\"name\":\"solver\",\"provider\":\"openai\",\"model\":\"gpt-4o-mini\",\"prompt_id\":\"$P\",\"kind\":\"solver\"}" | jq -r .id)
R=$(curl -sX POST :8000/api/workspaces/$WS/runs -H 'content-type: application/json' \
     -d "{\"workspace\":\"$WS\",\"agent_id\":\"$A\",\"prompt_id\":\"$P\",\"provider\":\"openai\",\"model\":\"gpt-4o-mini\",\"max_turns\":20,\"config_override\":{\"budget_usd\":0.05}}" \
     | jq -r '.[0].run_id')

# watch the run via the JSONL summary, polling
while true; do
  curl -s ":8000/api/workspaces/$WS/runs/recent" \
    | jq -r ".[] | select(.run_id == \"$R\") | \"\(.status) turns=\(.turns) cost=\(.cost_usd)\""
  curl -s ":8000/api/runs/active" | jq -e ".[] | select(.run_id == \"$R\")" >/dev/null || break
  sleep 1
done
```

### Pick a sensible default model per provider

There is no hardcoded backend default — the dashboard reads
`workspace.default_model` and falls back to whatever the caller passes.
Suggested cheap-and-fast defaults when you have to pick one:

| Provider      | Suggested model                                |
|---------------|------------------------------------------------|
| `openai`      | `gpt-4o-mini`                                  |
| `claude_code` | `claude-haiku-4-5` (or current cheapest Haiku) |
| `fake`        | omit (none)                                    |

Anthropic model names roll forward; check the model registry endpoint
(`GET /api/models`) for what's actually live before defaulting. The
workspace-default override means a stale value can survive in
surprising places — when in doubt, pass `model` explicitly in the
launch body.

### Bulk-clean test workspaces

Probes that mint workspaces should clean up after themselves. To sweep
existing leftovers without touching `default`:

```sh
curl -s :8000/api/workspaces \
  | jq -r '.[] | select(.id != "default") | .id' \
  | xargs -I{} curl -s -X DELETE :8000/api/workspaces/{}
```

`DELETE /api/workspaces/{ws}` is full `rmtree` — gone is gone. Verify
the list before running this on a real environment.

## Don't-leak guidance

These mistakes are easy to make and harm the user's environment:

- **Don't leave probe workspaces behind.** Any test that mints a
  workspace via API should `DELETE` it on success too — `try ...
  finally` in your script. Failing tests can leave workspaces for
  later inspection, but mark them with a recognizable prefix
  (`probe-`, `journey-`) so a `xargs DELETE` sweep is safe.
- **Don't write to `$RUBIKS_DATA_DIR/debug.jsonl` from a probe loop.**
  The file is shared with the running dashboard; flooding it costs
  the user's diagnostic context. If your probe needs its own log,
  write to `/tmp/`.
- **Don't introduce a parallel state path in the frontend.** The UI
  source of truth lives in `web/src/lib/stores/ui.svelte.ts`. Cross-
  component selection (active prompt, active agent, focused run) is
  already on store fields — read them, don't proxy through `focused`.
- **Don't mock the database in tests.** The harness's tool-state
  threading has subtle bugs that only show up in subprocess + real
  observe paths; mocked tests have shipped wrong behavior more than
  once.
- **Don't skip git hooks** (`--no-verify` etc.) unless explicitly
  asked. If a hook fails, fix the underlying issue.

## When something doesn't work

1. **The dashboard's debug timeline is the first stop.** `tail -f
   $RUBIKS_DATA_DIR/debug.jsonl` while reproducing. Filter with
   `jq -c 'select(.loc | startswith("dashboard."))'` etc.
2. **The Python server log** lives at `/tmp/rubiks-dashboard.log`
   when started via the journey scripts; otherwise wherever the
   user pointed uvicorn's stdout.
3. **The summary endpoint is sometimes 404 right after launch** —
   `POST /runs` returns the run id before the harness has flushed
   `run_start` to JSONL. Retry briefly (the dashboard frontend uses a
   1.5 s exponential budget, mirror that pattern).
4. **`make test`** runs the Python suite; **`cd web && pnpm test`**
   runs Vitest; **`web/scripts/probe.mjs`** drives Playwright against
   a running dashboard, with **`web/scripts/_steps/`** holding the
   journey configs / scratch artifacts the probe consumes and writes.

## Conventions for files you create

- **Comments**: only when the *why* is non-obvious. Don't restate the
  *what*. No multi-paragraph docstrings on functions where the name
  + signature already say it.
- **No emoji** in code, comments, or commit messages unless explicitly
  asked.
- **No CLAUDE.md / AGENTS.md / README.md edits without being asked.**
  These are user-curated.
- **One commit message per logical change.** If a hook fails, fix the
  cause and create a *new* commit. Never `--amend` after a hook
  failure (you'd modify the previous, unrelated commit).

## Anything missing?

This file is the cross-agent contract. If the project gains a new
control plane (say, a management MCP server for prompt/agent/run
CRUD), add it here under "Control plane" with concrete examples —
don't bury it in a sibling doc.
