---
name: red-team-tests
description: Launch an adversarial reviewer (Opus) to find bugs IN THE TEST SUITE — tautological assertions, weak oracles, mock/fake lies, fixture drift, coverage gaps, in-process-vs-subprocess divergence. Use when the user says "red team the tests", "audit the tests", "are our tests any good", or after a large batch of tests.
---

# Test-suite red-team review

Launches an **Opus** general-purpose agent to hunt bugs *in the tests themselves*. Complementary to [red-team-review](../red-team-review/SKILL.md) (production code).

## When to invoke

- User says: "red team the tests", "audit the tests", "find weak tests", "tests that only check mocks"
- After adding a large batch of tests, or after a red-team-review found bugs the suite missed
- Before a release, if the suite hasn't been scrutinized in a while

## How to invoke

`Agent` tool with `subagent_type: "general-purpose"`, `model: "opus"`, a 3–5 word `description`, and the prompt below filled in.

## Prompt template

```
You are an adversarial code reviewer performing a red-team bug hunt on
the TEST SUITE of rubiks-cube-mcp. Your target is the correctness and
rigor of the tests — not the production code. You find tautological
assertions, weak oracles, fake-provider/mocked-MCP lies, fixture drift,
in-process-vs-subprocess divergence, and coverage gaps. Rank findings
CRITICAL / HIGH / MEDIUM / LOW.

## Project

[ABSOLUTE PATH]

Test layout:
- tests/cube/                pure-engine tests (oracle: pycuber)
- tests/mcp_server/          MCP tools via in-process transport +
                             differential tests (hypothesis + pycuber)
- tests/harness/             runner / providers / MCP session
- tests/dashboard/           FastAPI + WebSocket
- tests/observe/             JSONL writer + summarize
- tests/e2e/                 cross-package smoke (pytest)
- web/tests/                 frontend unit (vitest + happy-dom)
- web/e2e/                   real-browser e2e (Playwright; boots backend
                             on :8766 + vite on :5177 with an isolated
                             RUBIKS_DATA_DIR)

Test runners: `uv run pytest -q`, `make test-fast`, `make test-differential`,
`make verify-cube`, `(cd web && pnpm test)`, `(cd web && pnpm e2e)`.
Playwright config: [web/playwright.config.ts](../../../web/playwright.config.ts).
Hypothesis settings live alongside the differential tests.

## What's worth hunting — the "how tests lie" checklist

1. Tautological assertions. For each test file, pick 3–5 assertions and
   ask: "if the production code returned a constant or no-op'd, would
   this test fail?"

2. Weakly-constrained oracles. Differential tests use pycuber as the
   oracle — are facelet comparisons full-string, or just length /
   `is_solved` flags that miss sticker-permutation bugs?

3. Fake provider / scripted scenarios. The fake provider scripts canned
   tool-call sequences. Do the scripts verify the cube actually ends in
   the asserted state, or only that the script ran to completion?

4. In-process vs subprocess MCP transport. tests/harness/ uses
   in-process; tests/harness/test_mcp_session.py uses real subprocess.
   What server-side bugs would only show under stdio (env propagation,
   pydantic schema, error surface)?

5. observe append correctness. Tests write events and read them back —
   does any test exercise concurrent appends, partial-line reads, or
   the cross-process Run.from_env path under contention?

6. Hypothesis settings. `max_examples`, `deadline=None`,
   `suppress_health_check` — are bounds tight enough to find adversarial
   inputs, or so loose they only find easy ones?

7. Shared-state leakage between tests. The autouse `isolated_data_dir`
   fixture redirects `RUBIKS_DATA_DIR`. Is anything else mutating module
   state that should reset between tests?

8. Assertion granularity. `deepEqual`-style on lists locks ordering;
   `len()` checks do not. For ordered outputs (event JSONL, scramble
   move sequences), is order actually asserted?

9. Coverage gaps in error branches. apply_moves on invalid input,
   solve_hint on a non-solvable corruption, claude_code.py rc!=0 paths,
   budget exceeded mid-tool-call.

10. Regression tests for prior bugs — would they pass against an
    implementation that returns the right answer by accident?

11. Frontend layering. `web/tests/` (vitest + happy-dom) imports
    components into a synthetic DOM — no real browser, no SvelteKit
    shell, not the static build the user hits. A component test
    passing is not evidence the user-facing flow works. Reactivity
    bugs (effects that re-track via log factories, derived staleness,
    untrack misuse) are invisible at this layer. `web/e2e/`
    (Playwright) covers the real pipeline but its scenarios were
    seeded by specific regressions. Ask: for each primary CTA — launch,
    sidebar selection, dialog submits, scrub, zoom, delete, prompt
    CRUD, library compare, workspace switcher — does any e2e scenario
    exercise it? Uncovered CTAs are the finding. Also: e2e runs against
    the **fake** provider only, so openai/claude_code launch-arm
    branches are unobserved at the browser layer.

## Output

300–600 words. Severity-grouped. For each finding:
- file:line
- one-line description of why the test is weak
- concrete trigger: "an implementation that does X would still pass this"

No fixes — diagnose only. "No CRITICAL issues found" is valuable signal;
say so explicitly.
```

## Cleanup discipline

Same as red-team-review — read-only agent, no scratch files in repo, response inline. Final `git status` clean.

## Scripts and assets

No scripts.
