# AGENTS.md

Cross-tool guide for any coding agent (Claude Code, Codex, Cursor,
Aider, etc.) working in this repo. Tool-agnostic. For Claude-specific
preferences, see also [.claude/CLAUDE.md](.claude/CLAUDE.md).

## What this project is

`rubiks-cube-mcp` is a uv workspace of small Python packages plus a
SvelteKit dashboard:

- **`cube`** — the cube engine (state + moves + solver wrapper).
- **`mcp_server`** — FastMCP server exposing `apply_moves`, `scramble`,
  `solve_hint` over stdio.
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

### Realtime (WebSocket)

```
WS /ws/workspaces/{ws}                      # lifecycle: run_started / run_ended / run_cancelled / prompt_changed / agent_changed
WS /ws/workspaces/{ws}/sessions/{sid}       # full event stream for a session (run_start, tool calls, run_end)
```

Subscribe to the workspace socket if you want CRUD broadcasts (any
client mutation lands here within ~5 ms). Subscribe to the session
socket only when you need per-event fidelity.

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

| Provider | Default model |
|---|---|
| `openai` | `gpt-4o-mini` |
| `claude_code` | `claude-sonnet-4-5` |
| `fake` | omit (none) |

The wizard auto-fills these. Outside the wizard, prefer them too —
the workspace-default override above means stale values survive in
surprising places.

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
   runs Vitest; **`web/scripts/_iter/`** holds Playwright probes for
   end-to-end flows.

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
