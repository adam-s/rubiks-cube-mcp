---
name: red-team-mutation
description: Launch an adversarial mutation-testing agent (Opus) that injects targeted regressions into production code, runs the test suite, and reports which mutations SURVIVED — surviving mutations are direct evidence of test-coverage gaps. Use when the user says "trickster", "mutation test", "break the code", "can the tests catch regressions", "grade the tests".
---

# Mutation red-team (the trickster)

Launches an **Opus** general-purpose agent that picks a load-bearing invariant, silently mutates it in an isolated git worktree, runs the test suite + cube verifier, and reports the verdict per mutation.

**Surviving mutations are the finding.** A SURVIVED mutation means the suite couldn't tell broken code from working code — a concrete coverage gap pointing at a specific invariant no test enforces. Complementary to [red-team-review](../red-team-review/SKILL.md) (static prod) and [red-team-tests](../red-team-tests/SKILL.md) (static tests).

## When to invoke

- User says: "trickster", "mutation test", "break the code", "grade the tests", "can my tests catch regressions"
- After red-team-review finds a prod bug, to confirm the regression test you just added catches future recurrences
- After a large PR that added production code
- Proactively on invariants the user flags as load-bearing

## How to invoke

`Agent` tool with:
- `subagent_type: "general-purpose"`
- `model: "opus"`
- `isolation: "worktree"` — **mandatory**. The agent edits production code; the worktree auto-cleans on a clean revert.
- 3–5 word `description`
- One agent invocation per mutation. To cover N mutations, issue N parallel `Agent` calls in a single message.

## Curated mutations (this project)

Hand-pick from load-bearing invariants. Random mutants have terrible signal-to-noise. Starter set:

1. **apply_moves token loop** — in [packages/cube/src/cube/moves.py](../../../packages/cube/src/cube/moves.py), drop or skip a token in the move-sequence loop. The kociemba differential tests must catch this immediately.
2. **scramble seed determinism** — in [packages/cube/src/cube/scramble.py](../../../packages/cube/src/cube/scramble.py), replace the seeded RNG with `random.Random()` (no seed). A principled suite must assert `scramble(seed=k)` is reproducible.
3. **solver round-trip** — in [packages/cube/src/cube/solver.py](../../../packages/cube/src/cube/solver.py), drop the kociemba result's last token. `test_scramble_then_solve_roundtrip` should fail across many seeds.
4. **runner facelet injection** — in [packages/harness/src/harness/runner.py](../../../packages/harness/src/harness/runner.py), comment out the `if name in _FACELET_TOOLS: args["facelet"] = facelet` line. Cube state stops threading; agent runs should stop solving.
5. **runner solved detection** — change the final `is_solved = facelet == SOLVED_FACELET and any_tool_call` to drop the `and any_tool_call`. A test must assert that an agent that emits no tool calls is NOT marked solved.
6. **Run.log newline** — in [packages/observe/src/observe/writer.py](../../../packages/observe/src/observe/writer.py), drop the trailing `"\n"` in `Run.log`. JSONL parsing should break in dashboard / summarize tests.
7. **Run.from_env all-or-nothing** — change the `if not (proj and sid and rid)` guard to `if not proj`. Two-of-three env vars now silently produces a malformed Run.
8. **mcp_server apply_moves error path** — in [packages/mcp_server/src/mcp_server/tools.py](../../../packages/mcp_server/src/mcp_server/tools.py), change the `except Exception` in `apply_moves` to swallow + return success. Invalid-move tests should catch this.
9. **claude_code env propagation** — in [packages/harness/src/harness/claude_code.py](../../../packages/harness/src/harness/claude_code.py), drop the `**run.env()` from the env dict passed to the subprocess. Server-side observe writes stop happening; the claude_code happy-path test should fail.
10. **dashboard realtime stop condition** — in [packages/dashboard/src/dashboard/realtime.py](../../../packages/dashboard/src/dashboard/realtime.py), invert a stop/continue branch. WS round-trip tests should catch this.
11. **TimeStrip domain effect re-tracks currentT** — in [web/src/lib/components/timestrip/TimeStrip.svelte](../../../web/src/lib/components/timestrip/TimeStrip.svelte), unwrap the `untrack(() => { ... })` around the `ui.currentT` read in the domain effect (or add `currentT: ui.currentT` back into the `log()` data factory). Either re-introduces the reactivity coupling that resets timeline zoom on every scrub. The `web/e2e/run-lifecycle.spec.ts` wheel-zoom scenario must catch this; vitest+happy-dom cannot.

Each targets a named invariant or a prior regression test. SURVIVED on any of them is a specific, actionable coverage gap. Frontend mutations (#11 onward) require running `(cd web && pnpm e2e)` in addition to pytest.

## Prompt template

ONE mutation per agent invocation.

```
You are a trickster. Your job is to introduce a specific regression
into production code, run the test suite, and report whether the tests
caught you. You are operating in an isolated git worktree — edit
freely, the tree is disposable.

## Rules

- Apply EXACTLY the mutation specified below. Do not invent others.
- Do not touch any test file, fixture, or unrelated module.
- After applying the mutation, run the suites that could plausibly
  observe it. Backend mutations (anything outside `web/`):
    uv run ruff check . && uv run pytest -q && uv run python scripts/verify_cube_claims.py
  Frontend mutations (anything under `web/`): also run
    (cd web && pnpm check && pnpm test && pnpm e2e)
  Capture stdout+stderr. Note which step failed (if any).
- Revert the mutation (`git checkout -- <file>`) before exiting so the
  worktree auto-cleans.

## Mutation

File: [ABSOLUTE PATH]
Change: [EXACT BEFORE → AFTER]
Reasoning-for-humans: [one sentence — which invariant this probes]

## Verdict

Report exactly:
- CAUGHT if any verification command failed after the mutation
- SURVIVED if all of them passed

For CAUGHT: name the failing test(s). One to three sentence summary —
specific to the invariant, or incidental?

For SURVIVED: state what the code now does incorrectly, and speculate
on what test would have caught it. No fix — diagnosis only.

## Output format

~150–300 words. Lead with the verdict. Before exiting, `git status`
must be clean. Verify and report.
```

## Reading the results

- **Mutation score** = CAUGHT / total. <80% weak, <50% dangerous.
- **Surviving mutations by invariant** = your prioritized missing-test list.
- **Compare to prior runs** — a CAUGHT-now-SURVIVED mutation means a recent change weakened a test.

Don't chase 100%. Some mutants are equivalent; some invariants are unobservable at the test boundary. Find the ones that *should* be observable but aren't.

## Cleanup discipline

Stricter than the read-only red-team skills.

- `isolation: "worktree"` handles the happy path; clean revert auto-deletes.
- If the agent leaves uncommitted changes, the harness returns the worktree path. Inspect once, then `git worktree remove <path>`.
- Mutation findings inline in the conversation, not in a `.md` file.
- Before returning control: `git status` clean on main tree, `git worktree list` shows no stray entries.

If a worktree is preserved (SURVIVED + user wants to inspect), surface the path explicitly.

## Scripts and assets

No scripts. If the mutation set grows past ~20, consider a small driver here that reads `mutations.json` and spawns parallel `Agent` calls. Don't add it to the project's main `scripts/` tree.
