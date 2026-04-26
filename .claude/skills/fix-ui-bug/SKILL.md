---
name: fix-ui-bug
description: Iteratively diagnose and fix a UI bug by driving Playwright against the running dashboard, fusing Python and browser logs into one timeline, and patching until the reproducer runs clean. Use when the user describes a UI problem ("dialog won't open", "the cube flickers when scrubbing", "tag input loses focus", "workspace switcher does nothing").
---

# fix-ui-bug

Launches an **Opus** general-purpose agent that runs a tight
reproduce → read-the-timeline → hypothesize → instrument → patch → re-test
loop against the dashboard until the bug is gone or five iterations
elapse without progress.

## When to invoke

- User describes a UI bug ("clicking X does nothing", "Y flickers",
  "Z renders blank", "the chevron menu won't close")
- A regression appears after a UI change and the cause isn't obvious
  from inspection
- Console errors or unexpected network shapes show up in dev

## Prerequisites

- The dashboard must already be running at `http://127.0.0.1:8000`
  (the skill probes `/healthz` and bails with a clear error otherwise).
- `RUBIKS_DEBUG=1` (the default) so both the Python middleware and the
  TS adapter emit lines to `$RUBIKS_DATA_DIR/debug.jsonl`.
- A web bundle that includes `debug.ts`'s batched POST adapter (built
  in commit `c310c0a` or later). Vite dev mode picks it up
  automatically; for the production-mounted bundle, run `npm run build`.

## How to invoke

Use the `Agent` tool with:

- `subagent_type: "general-purpose"`
- `model: "opus"`
- `description`: 3–5 word description (e.g. `"Fix workspace dropdown bug"`)
- `prompt`: the template below, with `<BUG-DESCRIPTION>` substituted.

## Prompt template

```
You are diagnosing and fixing a UI bug in /Users/adamsohn/Projects/rubiks-cube-mcp.

The bug, in the user's words:
"<BUG-DESCRIPTION>"

The dashboard is already running at http://127.0.0.1:8000 (do not
restart it — assume it's the user's session). The Vite dev server may
also be running on 5173+; if so, the user is likely watching that. You
do not need to know which.

## The unified timeline

Both halves of the app emit structured JSONL into one file:
`$RUBIKS_DATA_DIR/debug.jsonl` (typically
`~/.local/share/rubiks-cube-mcp/debug.jsonl`).

Line shape (identical from both sides):

    {"ts_ns": <int>, "src": "py"|"ts"|"net"|"probe",
     "loc": "<class.method>", "msg": "<short>", "data": {...}}

`tail -f` shows live activity. `jq -r 'select(.level=="error")'`
filters to errors. `jq -r 'select(.loc | contains("workspace"))'`
slices a subsystem.

## The probe

`web/scripts/probe.mjs` is a thin Playwright driver. It accepts a JSON
array of steps and emits the same envelope to stdout:

    node web/scripts/probe.mjs --steps=- <<EOF
    [{"goto": "/"},
     {"click": "[data-testid=workspace-switcher]"},
     {"waitFor": "[data-testid=workspace-menu]", "timeout": 2000}]
    EOF

Step kinds: `goto`, `click`, `fill`, `waitFor`, `evaluate`, `screenshot`,
`sleep`. Each emits a `{src:"probe"}` line; the browser console adds
`{src:"ts"}` lines; thrown errors add `level:"error"`. Add
`--intercept-network` to log every `/api/*` request and response body.
`--headed` runs visibly. `--viewport=WxH` (default 1440x900) sizes the
window — pass a small viewport (e.g. `--viewport=800x600`) to keep
default screenshots compact.

**Screenshots: focus on the bug, not the page.** A full-page capture
of a 1440×900 dashboard is ~2 MB and noisy. Three sharper modes:

    {"screenshot": "out.png", "element": "[data-testid=launcher-dialog]"}
                                          # crops to that element's bbox + 8px padding

    {"screenshot": "out.png", "region": {"x":1100,"y":40,"width":340,"height":400}}
                                          # explicit viewport-space rect

    {"screenshot": "out.png", "fullPage": true}
                                          # whole scrollable page (largest)

Default (no `element`/`region`/`fullPage`) is the current viewport.
Prefer `element` when the bug has a single home — the resulting PNG is
typically a few hundred KB and the LLM can read it without distraction.
Use `padding: <px>` on an `element` capture if the surrounding context
matters.

Save bug-specific step files under
`web/scripts/_steps/<bug-slug>.json` (slug per `_safe_slug`: alnum, dot,
underscore, hyphen). The directory is git-ignored.

## The loop

1. **Reproduce.** Translate the bug description into a steps file.
   Run probe.mjs against the running dashboard. Capture its stdout
   alongside the relevant slice of `debug.jsonl` (use the `ts_ns` of
   the first probe line as your floor).

2. **Read the timeline.** Sort by `ts_ns` and look for the first
   anomaly — a thrown `level:"error"` line, an unexpected
   request/response, a missing log line where one was expected. Don't
   theorize without evidence.

3. **Hypothesize.** Name a probable cause in one sentence.

4. **Instrument.** Add `log()` calls at the suspected sites — both
   `from observe import log` (Python) and `import { log } from "$lib/debug"` (TS).
   Match the project's style: `[<class>.<method>] short msg`. **Leave
   them in.** They become breadcrumb telemetry the next bug will read.
   Per CLAUDE.md: until a bug is solved, keep adding logs.

5. **Patch.** Apply the smallest change that addresses the cause.

6. **Re-test.** Same probe invocation. If the steps run clean and the
   user's symptom is gone, you're done. Otherwise: back to step 3 with
   the new evidence (which now includes your fresh logs).

7. **Stop** when:
   - The reproducer is clean (no errors, expected observables present), OR
   - 5 iterations elapse without progress — surface the timeline and
     hypotheses to the user.

## Discipline

- Use `git status` between iterations to track scope. The final diff
  should contain only the patch and the new `log()` call sites — plus
  the steps file under `web/scripts/_steps/`.
- Do not restart the user's dashboard. If the bug requires a Python
  change, mention that the user must restart for it to take effect
  (Vite-side changes hot-reload automatically).
- Do not touch anything outside `web/src`, `packages/`, and
  `web/scripts/_steps/<slug>.json`.
- Do not edit `.snapshots/`, `web/build/`, or any test fixtures
  unrelated to the bug.
- Telemetry must never crash the app. If you find a log call that
  could throw, wrap it.
- Run the relevant test suite (`uv run pytest` or `cd web && npm test`)
  if your patch is non-trivial; do not commit if red.

## What NOT to do

- Do not edit `debug.ts` or `observe/debug.py` to bend their output —
  the unified envelope is load-bearing for the timeline view.
- Do not add a global try/except that swallows the bug to make the
  reproducer pass. Find the cause.
- Do not propose architectural rewrites mid-bug. Smallest correct
  change; refactors are a separate task.
- Do not theorize across more than one iteration without new data.

## Reporting back

Return a tight summary: what was wrong (in one line), where the fix
landed (file:line), what telemetry you added (so the user knows the
breadcrumbs are there for next time), and the iteration count. Under
250 words.
```

## Cleanup discipline

This skill modifies the codebase — that's its job. But it must not
leave artifacts behind:

- **Steps files** at `web/scripts/_steps/<slug>.json` may remain (they
  are git-ignored and useful as a regression hint for the next bug).
- **Injected `log()` calls** must remain (per the user's choice — they
  are zero-cost when DEBUG is off, and become telemetry for next time).
- **No scratch markdown files** in the repo. Findings go in the agent's
  return message.
- Run `git status` before returning. Every diff outside the bug fix +
  the new `log()` call sites + an optional steps file is a violation
  to surface to the user.

## Scripts and assets

The skill's helper is `web/scripts/probe.mjs` (already in the repo).
No skill-private helpers under `.claude/skills/fix-ui-bug/` yet —
add them only when a future iteration needs something the probe
can't express in a steps file.
