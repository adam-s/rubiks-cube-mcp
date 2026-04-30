---
name: mcp-control
description: Drive the running dashboard from a chat LLM via the `mcp_control` MCP server — create prompts, launch runs, run evolution loops, and "play piano" on the open dashboard tab (focus a run, switch view, scrub the timeline) all from native MCP tool calls. Use when the user asks to install mcp_control in a chat client (Claude Code / Claude Desktop / Cursor / Continue); or wants the LLM to drive the dashboard end-to-end (create → launch → wait → navigate); or asks about player-piano commands, `wait_run`, or running an evolution loop from chat. **Not** the right skill if the user is scripting curl directly (use `dashboard-api`).
---

# mcp-control

The dashboard's HTTP API (see [dashboard-api](../dashboard-api/SKILL.md))
is everything an external LLM needs to run end-to-end loops. The
`mcp_control` package wraps that surface as **native MCP tools** so an
MCP-aware chat client (Claude Code, Claude Desktop, Cursor, Continue,
…) sees them directly instead of constructing curl commands.

It also exposes a **player-piano UI command channel**: tools that
publish to `POST /api/ui/command` and fan out over `/ws/ui` to every
open dashboard tab, which applies the command through the existing
`ui` setter cascade. Effect: the LLM creates a prompt, launches a run,
then says "navigate to it" — and the dashboard automatically focuses
the run, switches view, etc. The UI is a player piano whose keys the
LLM presses.

For the underlying HTTP surface this skill wraps, see the
`dashboard-api` skill. For project-wide architecture, see
[.claude/reference/project-architecture.md](../../reference/project-architecture.md).

---

## Installing mcp-control in a client

Start the dashboard first (`make serve`), then point your client at
the workspace-level `mcp_control` module.

### Claude Code (project-scoped, checked into git)

The repo ships a `.mcp.json` at the root; cloning + `make serve` is
all that's needed. To re-register from scratch:

```sh
claude mcp add --scope project mcp-control \
  -e RUBIKS_DASHBOARD_URL=http://127.0.0.1:8000 \
  -- uv run --package mcp_control python -m mcp_control
claude mcp list                                # ✓ Connected
```

For a per-user override (not in version control), use
`--scope local` instead — the entry lands in `~/.claude.json` keyed
by project path.

### Claude Desktop

`~/Library/Application Support/Claude/claude_desktop_config.json`:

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

### Cursor / Continue / other MCP clients

Same `mcpServers` shape. `RUBIKS_DASHBOARD_URL` defaults to
`http://127.0.0.1:8000`, so the env var is only required if you run
the dashboard on a different port.

### Gate

The dashboard must be running with `RUBIKS_DASHBOARD_ALLOW_LAUNCH=1`
(the same gate as every other mutating endpoint). Without it, every
mcp_control tool returns the launch-gate `403` message via
`humanizeApiError`.

---

## Tool surface (read these before driving)

### Resource tools — HTTP wrappers

```text
dashboard_health()
list_workspaces()  /  get_workspace(ws)  /  create_workspace(id, name?)  /  delete_workspace(ws)
list_prompts(ws)  /  get_prompt(ws, id)
create_prompt(ws, name, body, tags?)        # mints v1
add_prompt_version(ws, prompt_id, body)     # appends v2, v3, …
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

### Evolution-loop tools — orchestrator-driven prompt iteration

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

### Player-piano tools — drive the open dashboard tab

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
ui_open_dialog(name)   /  ui_close_dialog(name)         # wizard, evolve, settings, …
ui_get_state()                                          # read current ui store snapshot
```

Each player-piano call publishes one command to `/ws/ui`. Every open
dashboard tab applies it through the `ui` setter cascade, so all
existing invariants (selection clears on workspace switch, playback
resets on run change, view-mode URL sync) are preserved automatically.
`ui_get_state()` is the round-trip — call it to **read** the
dashboard's current selection / view / playback state before deciding
what to push next, instead of guessing.

---

## `wait_run` — the missing ergonomic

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
`0.5s`). On timeout it returns the in-progress summary with
`wait_timed_out: true` so the caller can branch on it.

---

## Running an evolution loop from a chat LLM

The orchestrator + solver pattern in three tool calls:

```text
create_agent(ws, name="orch-1", provider="openai", model="gpt-4o-mini",
             kind="orchestrator")                                       → orch_id
create_agent(ws, name="solver-1", provider="openai", model="gpt-4o-mini",
             prompt_id=target, kind="solver")                            → solver_id
start_loop(ws, target_prompt_id=target, orchestrator_agent_id=orch_id,
           solver_agent_id=solver_id, iteration_budget=5,
           cost_budget_usd=0.10)                                        → {id, …}

# Watch progress:
get_loop(ws, loop_id)            # poll until status != "running"
                                 # OR subscribe to /ws/workspaces/{ws} for
                                 # loop_iteration_completed + loop_ended
# Stop early if needed:
cancel_loop(ws, loop_id)
# If something goes systemically wrong:
stop_all_loops_global()
```

**Never** start a loop without an explicit `cost_budget_usd` you're
OK losing entirely. The dashboard enforces it server-side, but the
LLM driving the loop still owns picking a sane ceiling — defaults
don't exist for a reason. After every iteration,
`loop_spend_updated` fires on the workspace WS with the new
cumulative spend; the UI status strip renders this live so the user
sees money draining in real time.

---

## Follow-LLM toggle

The dashboard's topbar has a small `follow` / `manual` chip. When
"follow" (default), every player-piano command takes effect. When
toggled off, commands keep arriving over `/ws/ui` but the dispatcher
no-ops — the user retains full manual control of the dashboard while
an LLM is also running. Setting persists in localStorage.

When the LLM should remain *audible but not in control* (e.g., a
demo where the user wants to drive themselves), tell them to flip
the chip. The LLM doesn't need to know — its calls keep working,
they just no-op until the user flips it back.

---

## End-to-end smoke test

From a chat session with `mcp_control` wired up:

> Create a prompt called `chat-test` with body
> `"You are a Rubik solver. Use the tools."` in the `default`
> workspace. Launch a fake run on it (provider=fake,
> scenario=perfect), wait for completion, then navigate the
> dashboard to it.

The LLM calls (in order) `create_prompt → create_agent (or reuse) →
launch_run → wait_run → ui_navigate_to_run`. The dashboard, if open,
auto-focuses the new run while the chat surfaces the run's status.
Two-tab smoke: open the dashboard in two tabs; both follow.

---

## Hard rules

- **`cost_budget_usd` is mandatory on every `start_loop`.** No
  defaults — pick a sane ceiling.
- **`stop_all_loops_global()` is the kill switch.** Surface it
  prominently if loops are running.
- **`ui_get_state()` before deciding what to push.** Don't guess at
  the dashboard's current state.
- **Don't spam player-piano commands in a loop.** Each command is
  visible to the user as a UI change; rate-limit human-paced.

For the underlying HTTP surface, see
[dashboard-api](../dashboard-api/SKILL.md). For project conventions,
see [.claude/CLAUDE.md](../../CLAUDE.md). For architecture, see
[.claude/reference/project-architecture.md](../../reference/project-architecture.md).
