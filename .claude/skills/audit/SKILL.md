---
name: audit
description: Run a bounded live audit of the harness against a real LLM provider over multiple seeds — captures solving behavior, costs, and divergence from the cube oracle. Bounded by wall time AND dollar budget — never unbounded. Use when the user asks to "audit", "live test", or "check whether the harness still solves with a real model".
---

# Live audit — real-LLM agent runs + deterministic divergence

A bounded multi-run check of the harness against a real provider (OpenAI or Claude Code), written through observe to JSONL, then analyzed against the cube oracle (kociemba). The skill itself does NOT use the `Agent` tool — it invokes the harness CLI via Bash and reads the resulting run files.

## When to invoke

- User says: "audit", "live audit", "check the agent against a real model", "does it still solve"
- Before/after a refactor that touches the runner, the system prompt, or the tool surface — verify behavior held against a real LLM, not just fakes
- Periodically to catch model drift the fake-provider scenarios can't see

## How it works

1. **Run** the harness CLI N times with a fixed seed schedule, real provider, hard budget cap. Each run writes `~/.local/share/rubiks-cube-mcp/workspaces/<workspace>/sessions/<sid>/runs/<rid>.jsonl`.
2. **Analyze** the JSONLs against the cube oracle: did the agent's claimed-solved runs actually end at SOLVED? Which runs consumed the most turns? Which exhausted budget? Is the success rate stable run-to-run?

The analysis is set-membership and integer arithmetic — no LLM judgment.

## Defaults

```
--provider=openai             (or `claude` for the Claude Code path)
--model=gpt-4o-mini           (cheapest sane default)
--runs=8                      (enough for a stable success-rate signal)
--turns=20                    (per-run cap)
--budget=0.10                 (hard cap across all runs, USD)
--seed=42                     (the harness uses this; sweep is internal)
--workspace=audit-$(date -u +%Y%m%d-%H%M%S)
```

## Invocation pattern

```bash
LABEL="audit-$(date -u +%Y%m%d-%H%M%S)"

# 1. Run. Foreground; the harness's preflight and Budget cap protect spend.
uv run python -m harness \
  --provider openai --model gpt-4o-mini \
  --runs 8 --turns 20 --budget 0.10 \
  --workspace "$LABEL"

# 2. Analyze. Read the workspace's JSONL hierarchy and check against oracle.
uv run python scripts/audit_analyze.py --workspace "$LABEL"
```

If `scripts/audit_analyze.py` does not yet exist, the analysis can be done inline by reading the run files via `observe.list_runs` / `observe.summarize_run` and comparing `final_facelet` to the SOLVED constant — but prefer adding the helper script over inlining.

## Hard caps the skill MUST enforce

These exist to honor the project's "don't burn money" discipline.

- **Dollar budget:** never exceed `--budget=1.00` without explicit user justification. The harness's `Budget` will halt mid-run when hit.
- **Run count:** keep `--runs` ≤ 20. More runs add cost without information once success rate has stabilized.
- **Turn cap:** keep `--turns` ≤ 30. Higher caps amplify cost on stuck runs.
- **No background launches:** run the harness foreground. The OpenAI preflight prompts for confirmation; do not pipe `yes` to bypass.
- **No parallel audits:** one audit at a time per machine. Concurrent runs share state via the data dir and inflate cost.

If the user asks to override any cap, push back and ask for explicit justification before complying.

## Reading the result

Per-run summary (from `observe.summarize_run`):

- `status`: solved / abandoned / max_turns / budget_exceeded / error
- `is_solved`: true iff final_facelet == SOLVED
- `turns`, `tokens_in`, `tokens_out`, `cost_usd`
- `tool_call_count`, `tool_call_errors`

Workspace-level signal:

- **Success rate** = solved / total. A meaningful drop vs the prior audit is the headline.
- **Cost per solve** = total cost_usd / solved count. Drift here exposes provider pricing changes or prompt regressions.
- **Status histogram** — a spike in `error` or `budget_exceeded` is its own signal.
- **Phantom solves** — any run with `status == solved` but `final_facelet != SOLVED` is a CRITICAL bug. Surface immediately.

When relaying to the user: lead with success rate + cost, then phantom solves, then the per-run table. Skip per-run detail unless asked.

## Output structure

Audit data lives in the standard observe hierarchy:

```
$RUBIKS_DATA_DIR/workspaces/<label>/
  sessions/<sid>/
    session.meta.json
    runs/<rid>.jsonl
```

Audit-specific artifacts (analyzer output) go under `.audit/<label>/` if the analyzer writes any. Add `.audit/` to `.gitignore` if not already there.

## Cleanup discipline

- Foreground only — Ctrl+C halts the harness cleanly; verify with `ps aux | grep -E "(harness|mcp_server)"` if interrupted.
- The observe data dir accumulates locally. Clean periodically with `rm -rf ~/.local/share/rubiks-cube-mcp/workspaces/audit-*` if disk pressure becomes an issue.
- The audit and the harness fake-provider tests are independent test layers — audit does NOT touch fixtures or goldens; tests do NOT touch `~/.local/share/rubiks-cube-mcp/workspaces/audit-*`.

## Scripts and assets

The analyzer (`scripts/audit_analyze.py`) is the only project-level script tied to this skill. If a future version needs skill-local helpers (e.g. a cost-per-model lookup, a phantom-solve formatter), put them in this folder, not under the project's `scripts/` tree.
