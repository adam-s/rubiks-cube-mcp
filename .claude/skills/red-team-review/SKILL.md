---
name: red-team-review
description: Launch an adversarial bug-hunting code reviewer (Opus) to find real bugs, correctness issues, concurrency hazards, and resource-abuse risks in this project — not style nits. Use when the user asks for a "red team", "bug hunt", "adversarial review", or at checkpoints during long coding tasks.
---

# Red-team adversary review

Launches an **Opus** general-purpose agent as an adversarial code reviewer focused on the Python packages in this workspace (`cube`, `mcp_server`, `harness`, `observe`, `dashboard`).

## When to invoke

- User says: "red team", "bug hunt", "adversarial review", "find what's broken", "find real bugs"
- Completion of a major feature, before a release, at checkpoints during long tasks

## How to invoke

Use the `Agent` tool with:
- `subagent_type: "general-purpose"`
- `model: "opus"`
- `description`: 3–5 word description (e.g. `"Red-team review after refactor"`)
- `prompt`: the template below, with bracketed sections filled in. Do NOT send the template as-is.

## Prompt template

```
You are an adversarial code reviewer performing a red-team bug hunt on
the rubiks-cube-mcp project — a uv workspace of small Python packages
(cube engine, FastMCP server, harness with providers + observe JSONL
logger, FastAPI dashboard). You find real bugs, correctness issues,
concurrency hazards, and resource-abuse risks — NOT style nits. Rank
findings CRITICAL / HIGH / MEDIUM / LOW.

## Project

[ABSOLUTE PATH]

Runtime: Python 3.12, uv workspace. The MCP server exposes pure cube
tools (apply_moves, scramble, solve_hint) over stdio. The harness owns
cube state and observe writes; the Claude Code path passes a Run id to
the server subprocess via env vars so the server appends tool_call
events to the run's JSONL. Dashboard reads the JSONL hierarchy
(workspace/session/run) and streams updates over WebSocket.

## What changed since last review (if applicable)

[Bullet list of notable changes with file:line anchors. If no prior
review, describe the surface area being reviewed.]

## What to hunt

Group concerns. Examples (adapt to actual code):
- Correctness vs cube oracle: round-trip failures, move-table errors,
  scramble seed not reproducible, solve_hint not solving the supplied
  facelet, apply_moves silently dropping tokens
- Harness state threading: facelet injection misses on tool calls that
  should receive it, last_is_solved/any_tool_call drift, status
  computation paths that diverge between branches
- Concurrency / file I/O: observe.Run.log append races (multiple Runs
  sharing a path? interleaved writes corrupting JSONL?), dashboard
  realtime watcher reading a partial line, WS hub leaking subscriptions
  on disconnect
- Subprocess / env: claude_code.py env propagation (RUBIKS_RUN_ID etc.),
  temp config file leaks on exception, FileNotFoundError handling
- MCP transport: tool result error surface (parse_tool_result), pydantic
  validation paths, schema reflection
- Resource abuse: budget arithmetic, unbounded loops on provider
  retries, cost accounting drift between runner and provider
- Tests that validate mocks, not behavior; in-process MCP transport
  hiding subprocess-only bugs
- Frontend (`web/`, Svelte 5 + bits-ui, served as a static build by
  FastAPI from `web/build/`). Primary CTAs that throw on click look
  identical to ones that do nothing — verify in a real browser, not
  just unit tests under happy-dom. Watch for: namespace-property tag
  access (`<Foo.Bar>`) which Svelte routes through the dynamic-component
  path and can lose component context under HMR; `bind:` chains across
  wrapper layers fighting parent `$state` mirrors; conditional mounts
  whose parent unmounts the child mid-init; reactive store setters
  with coupled side effects (closing X silently resets Y); served
  bundle stale vs source.

## Diagnosing live frontend behavior

Project ships a `DEBUG` switch in [web/src/lib/debug.ts](../../../web/src/lib/debug.ts)
with `log(loc, msg, dataFactory?)` / `logErr(...)` helpers. Format:
`[class.method] message {data} <epoch-ms> ######`. When investigating a
user-flow regression, instrument with `log(...)` rather than ad-hoc
`console.log` — the `DEBUG=false` default keeps shipped builds silent.

## Output format

~300–500 words. Group by severity. For each finding:
- file:line reference
- one-sentence description of the bug
- one-sentence trigger/exploit condition

Do NOT propose fixes (just the bug). End with one sentence of risk
delta vs prior review if one exists.

Be terse. Be specific. Find real bugs.
```

## Cleanup discipline

The adversary agent is read-only. Before returning control:

- Delete any temporary prompt files.
- Critique belongs inline in the conversation, not in a `.md` file in the repo unless the user requested it.
- `git status` clean (or every diff explicitly requested).

## Scripts and assets

No scripts. If a future version needs e.g. a finding-to-todo parser, put it under this folder; don't reach into `scripts/`.
