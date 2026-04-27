# harness

Agent runner that loops a `Provider` against the cube tools served by
[`mcp_server`](../mcp_server/). The harness spawns `python -m mcp_server` as
a stdio subprocess and talks to it via the official `mcp` Python SDK; tool
implementations and the `observe` JSONL lifecycle live in the server, not
here.

## Providers

- **`fake`** — scripted tool calls; no network. Three preset scenarios in
  `harness.providers.fake`: `scenario_perfect_solve`, `scenario_use_hint`,
  `scenario_flail_then_quit`.
- **`openai`** — turn-by-turn agent loop against OpenAI chat-completions.
  Cheap-by-default; preflight gate prints a worst-case estimate before any
  request goes out.
- **`claude`** — shells out to `claude --print` (Claude Code in headless
  mode). Hands Claude Code an MCP config pointing at our `mcp_server`,
  waits, then reads the resulting run JSONL from disk. Use this for cheap
  iteration against Haiku without paying API costs.

## CLI

```bash
# Hermetic, no network:
python -m harness --provider fake --scenario perfect --runs 1

# Real OpenAI (gated by preflight):
python -m harness --provider openai --model gpt-4o-mini --runs 1 --turns 10 --budget 0.02

# Claude Code (free if you're logged in to claude):
python -m harness --provider claude --model haiku --runs 1 --turns 10
```

Flags: `--provider {fake,openai,claude}`, `--model NAME`, `--scenario
{perfect,hint,flail}` (fake only), `--runs N`, `--turns N`, `--budget USD`,
`--seed N`, `--prompt FILE`, `--project NAME`.

## Adding a turn-by-turn provider

Drop a module under `src/harness/providers/`. Implement the `Provider`
protocol (`async def query(system, messages, tools) -> ProviderResponse`).
The runner is provider-agnostic and just feeds `session.tools` (fetched at
runtime from the MCP server) into your provider, then dispatches the tool
calls back through the same session.

Self-driving providers — ones that run their own agent loop, like Claude
Code — don't fit `Provider` and live as standalone modules (see
[`claude_code.py`](src/harness/claude_code.py)).

See [`docs/architecture/LAYOUT.md`](../../docs/architecture/LAYOUT.md) for the workspace map.
