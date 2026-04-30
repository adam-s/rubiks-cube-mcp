---
name: dashboard-api
description: Reference and recipes for the dashboard's HTTP control plane on `:8000` — workspaces, prompts, agents, runs, evolution loops, websockets. Use when the user wants to drive the dashboard from curl / a script / Python without going through the UI; or asks how to launch a run, create a prompt, start an evolution loop, or bulk-clean workspaces via API; or asks to bring up the dashboard process. **Not** the right skill if the user wants chat-LLM-driven MCP tools (use `mcp-control`).
---

# dashboard-api

The dashboard's FastAPI surface on `:8000` is the **control plane** —
every entity (workspace / prompt / agent / run / loop) is created,
listed, and deleted through it. The MCP server (`packages/mcp_server`)
is what an agent *calls* during a run; the dashboard is what creates
and inspects runs. Use the HTTP API directly when you're scripting,
probing, or building tooling that needs to be MCP-client-agnostic.

For chat-LLM-driven flows (Claude Code / Cursor / Continue calling
tools natively), use the `mcp-control` skill instead — it wraps the
same surface as MCP tools and adds the player-piano UI commands.

For project-wide architecture context, see
`.claude/reference/project-architecture.md`.

---

## Bring the dashboard up

```sh
uv sync                            # one-time: install workspace deps
make build-web                     # build the Svelte bundle once
RUBIKS_DASHBOARD_ALLOW_LAUNCH=1 \
  uv run --package dashboard \
  uvicorn dashboard.app:app --port 8000
# health: curl http://127.0.0.1:8000/healthz  →  {"ok":true}
```

`RUBIKS_DASHBOARD_ALLOW_LAUNCH=1` gates **every mutating endpoint**
(POST/PUT/DELETE on workspaces, prompts, agents, runs, loops). Without
it, reads work but writes return `403`. The `make serve` target sets
this for you.

For OpenAI / Anthropic launches, the dashboard process needs the
matching API keys in its env (typically sourced from a project-local
`.env` before exec).

---

## API surface

All payloads JSON. Paths are versioned-by-convention into `/api/...`.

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
GET    /api/workspaces/{ws}/prompts/{prompt_id}           # one (full version history)
POST   /api/workspaces/{ws}/prompts                       # create OR new-version
                                                          #   create:  body: {name, body, tags?, variables?}
                                                          #   new-ver: body: {id, body[, name]}  (name inherited)
DELETE /api/workspaces/{ws}/prompts/{prompt_id}
```

### Agents

```sh
GET    /api/workspaces/{ws}/agents
GET    /api/workspaces/{ws}/agents/{agent_id}
POST   /api/workspaces/{ws}/agents          # body: {name, provider, model?, prompt_id?, kind?, tool_set?, default_config?}
PATCH  /api/workspaces/{ws}/agents/{agent_id}    # partial; missing fields preserved (uses model_dump(exclude_unset=True))
DELETE /api/workspaces/{ws}/agents/{agent_id}
```

The PATCH endpoint is the safe shape — **PUT does not exist** (returns
405). The route uses `body.model_dump(exclude_unset=True)` so only
fields the client actually sent are forwarded; absent fields keep
their stored value. This is the documented fix for the
PUT-with-Pydantic-defaults silent-clobber smell.

`provider` is one of `openai | claude_code | fake`. For `openai` and
`claude_code`, `model` is required. For `fake`, omit `model`.

### Runs (the launch endpoint is the meaty one)

```sh
POST   /api/workspaces/{ws}/runs                 # launch — body is a LaunchSpec
GET    /api/runs/active                          # all in-flight runs across workspaces
GET    /api/workspaces/{ws}/runs/recent?limit=50 # recent runs in this workspace
POST   /api/runs/{run_id}/cancel                 # stop an in-flight run (and descendants)

GET    /api/workspaces/{ws}/sessions
GET    /api/workspaces/{ws}/sessions/{sid}/runs
GET    /api/workspaces/{ws}/sessions/{sid}/runs/{run_id}/summary  # JSONL roll-up
GET    /api/workspaces/{ws}/sessions/{sid}/runs/{run_id}/state    # current cube state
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

**Pass `provider` and `model` explicitly in the launch body** even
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

**`cost_budget_usd` is required** — the dashboard refuses a loop
without an explicit ceiling. The pre-iteration check on the
orchestrator's own task aborts before the next sub-run if the budget
has been hit, even with the UI closed and the WS disconnected.

**`stop_all` is the user's safety net.** Returns inside ~6s with
`{stopped: [...], orphaned: [...]}`. Anything orphaned resisted
termination; escalate by terminating the dashboard process.
Idempotent — safe to call repeatedly.

### Realtime (WebSocket)

```text
WS /ws/workspaces/{ws}                  # lifecycle:
                                        #   run_started / run_ended / run_cancelled
                                        #   prompt_changed / prompt_deleted
                                        #   agent_changed / agent_deleted
                                        #   loop_started / loop_iteration_started
                                        #   loop_iteration_completed
                                        #   loop_spend_updated / loop_ended
WS /ws/workspaces/{ws}/sessions/{sid}   # full event stream for a session
                                        #   (run_start, tool calls, run_end)
```

`prompt_deleted` / `agent_deleted` carry the deleted id — clients with
that id pinned (open inspector, active selection) need to clear it
before their next fetch or it 404s.

Subscribe to the workspace socket if you want CRUD broadcasts (any
client mutation lands within ~5 ms). `loop_spend_updated` is published
after every iteration's cost roll-up — subscribe instead of polling
`get_loop`. Subscribe to the session socket only when you need
per-event fidelity.

---

## Recipes

### Create prompt → agent → launch run, then watch

```sh
WS=myws
curl -sX POST :8000/api/workspaces \
  -H 'content-type: application/json' \
  -d "{\"id\":\"$WS\",\"name\":\"$WS\"}"

P=$(curl -sX POST :8000/api/workspaces/$WS/prompts \
     -H 'content-type: application/json' \
     -d '{"name":"solve-cube","body":"You are a Rubik solver. Use the tools."}' | jq -r .id)

A=$(curl -sX POST :8000/api/workspaces/$WS/agents \
     -H 'content-type: application/json' \
     -d "{\"name\":\"solver\",\"provider\":\"openai\",\"model\":\"gpt-4o-mini\",\"prompt_id\":\"$P\",\"kind\":\"solver\"}" | jq -r .id)

R=$(curl -sX POST :8000/api/workspaces/$WS/runs \
     -H 'content-type: application/json' \
     -d "{\"workspace\":\"$WS\",\"agent_id\":\"$A\",\"prompt_id\":\"$P\",\"provider\":\"openai\",\"model\":\"gpt-4o-mini\",\"max_turns\":20,\"config_override\":{\"budget_usd\":0.05}}" \
     | jq -r '.[0].run_id')

# Watch the run via the JSONL summary, polling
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

Anthropic model names roll forward; check `GET /api/models` for what's
actually live before defaulting. The workspace-default override means
a stale value can survive in surprising places — when in doubt, pass
`model` explicitly in the launch body.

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

---

## Common failure modes

- **403 on every mutating call** → `RUBIKS_DASHBOARD_ALLOW_LAUNCH=1`
  isn't in the dashboard process's env. Restart with the gate.
- **404 on `/runs/{id}/summary` right after launch** → the harness
  hasn't flushed `run_start` to JSONL yet. Retry briefly (frontend
  uses a ~1.5 s exponential budget; mirror that pattern).
- **Provider silently swapped** → workspace `default_provider` /
  `default_model` overrode the agent / launch body. Pass `provider`
  and `model` explicitly in the launch body, every time.
- **Loop refuses to start** → `cost_budget_usd` is missing. There is
  no default; pick a ceiling you're OK losing entirely.
- **`prompt_deleted` / `agent_deleted` storm of 404s** → a client
  pinned the id and didn't clear it on the WS event. Subscribe to
  the workspace socket and drop pins on those messages.

---

## Hard rules

- **`cost_budget_usd` is mandatory on every loop launch.** No
  defaults. Pick a sane ceiling.
- **Don't leave probe workspaces behind.** Any test that mints a
  workspace via API should `DELETE` it on success too — `try ...
  finally` in your script. Mark workspaces with a recognizable prefix
  (`probe-`, `journey-`) so a `xargs DELETE` sweep is safe.
- **Don't write to `$RUBIKS_DATA_DIR/debug.jsonl` from a probe loop.**
  The file is shared with the running dashboard; flooding it costs
  the user's diagnostic context. If your probe needs its own log,
  write to `/tmp/`.

For broader project conventions, see
[.claude/CLAUDE.md](../../CLAUDE.md). For architecture
(packages, where state lives, how data flows), see
[.claude/reference/project-architecture.md](../../reference/project-architecture.md).
