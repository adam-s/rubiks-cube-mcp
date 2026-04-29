---
name: fix-ui-bug
description: Iteratively diagnose and fix a UI bug by driving Playwright against the running dashboard, fusing Python and browser logs into one timeline, and patching until the reproducer runs clean. Use when the user describes a UI problem ("dialog won't open", "the cube flickers when scrubbing", "tag input loses focus", "workspace switcher does nothing").
---

# fix-ui-bug

Launches an **Opus** general-purpose agent that runs a tight
reproduce → read-the-timeline → hypothesize → instrument → patch → re-test
loop against the dashboard until a probe + screenshot prove the bug is
gone. The agent does not return control to the user with status
updates, partial diagnoses, or "fix-pending-verification" reports —
only with verified proof, or with an explicit "I am stuck and here is
what I ruled out" surrender after every plausible avenue is exhausted.

CLAUDE.md's debug discipline applies in full: stack-trace-first
instrumentation, no-patch-before-data, saturate-don't-sprinkle the
top-of-trace file. The operational specifics below show how to honor
those rules for UI bugs (driving Playwright, fusing the timeline,
choosing screenshot crops, restart policy). Re-read CLAUDE.md before
the loop if it's been a while — the rules there are load-bearing,
not aspirational.

CLAUDE.md leaves room for fixing a bug directly when "you can see the
broken wire from static reading"; this skill enforces the stricter
form (instrument before patch) because by the time it's been invoked,
static reading has already failed — that's the only reason to spawn
an agent for a UI bug. Inside this skill, the static-shortcut is off.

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

CLAUDE.md describes the `$RUBIKS_DATA_DIR/debug.jsonl` envelope and
the `log()` / `logErr()` helpers in full. Operational shortcuts you'll
use during the loop:

- `tail -f $RUBIKS_DATA_DIR/debug.jsonl` — live activity.
- `jq -r 'select(.level=="error")'` — filter to errors.
- `jq -r 'select(.loc | contains("workspace"))'` — slice a subsystem.
- `src` is `py`, `ts`, `net`, or `probe` (probe.mjs adds its own line for each step).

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

- Element crop (bbox + 8px padding):

      {"screenshot": "out.png", "element": "[data-testid=launcher-dialog]"}

- Explicit viewport-space rect:

      {"screenshot": "out.png", "region": {"x":1100,"y":40,"width":340,"height":400}}

- Whole scrollable page (largest):

      {"screenshot": "out.png", "fullPage": true}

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

4. **Instrument.** Apply CLAUDE.md's stack-trace-first /
   saturate-don't-sprinkle rule. Use `from observe import log` (Python)
   and `import { log } from "$lib/debug"` (TS); style is
   `[<Class>.<method>] short msg`. Telemetry must never throw — wrap
   any log call that could. Leave the logs in once added.

5. **Patch — only after data.** Per CLAUDE.md's no-patch-before-data
   rule: do not apply any change until the post-instrumentation
   timeline shows the failing path with the new logs in place. The
   probe is cheap; one extra reload to confirm beats a wrong fix that
   masks the real cause. Once the timeline confirms the predicted log
   line fires (or fails to fire) at the predicted moment, apply the
   smallest change that addresses the cause.

6. **Re-test (non-skippable).** Re-run the SAME probe invocation against
   the running dashboard, AFTER the patch is in place and any required
   restart has happened. Vite source changes hot-reload; Vite config
   changes (`vite.config.ts`, `package.json`, dep installs) require
   restarting the Vite dev server — the agent does that itself, per
   the Restart policy in Discipline. Python `:8000` changes are
   surrender-grade (see Restart policy). The bug is not
   "fixed" because your hypothesis is elegant — it's fixed when the
   probe runs clean. Confidence in a diagnosis is not a substitute for
   evidence; the whole point of the probe is that it's cheap.

   Required artifacts before you may report success:
   - A post-fix probe stdout slice showing zero `level:"error"` lines
     in the relevant time window.
   - A screenshot (element-cropped, per the screenshot guidance above)
     showing the UI in its expected post-fix state — e.g. the dialog
     actually open, the menu actually closed, the value actually
     rendered. Save it under `web/scripts/_steps/` next to the steps
     file. Reference its path in your report.
   - If the bug had a reliable pre-fix screenshot, capture one of
     those too so the before/after pair is on disk.

   If the probe still shows the symptom: back to step 3 with the new
   evidence. Do not relabel the bug as "fixed pending user verification."

7. **Stop only when proven.** The single stop condition is: the
   reproducer runs clean (no `level:"error"` lines in the post-fix
   window) AND the post-fix screenshot shows the UI in its expected
   state. There is no iteration cap. Do not stop because you are out
   of obvious ideas, because the diagnosis "feels right," or because
   you've been at it a while. Cycle again: read the new timeline, add
   more `log()` calls (CLAUDE.md mandate: until a bug is solved, keep
   adding logs), search the web again with fresher search terms, try
   another hypothesis, run the probe.

   Do not return control to the user with an interim report,
   "fix-pending-verification" status, or "here's what I tried" essay.
   The user does not want updates; they want the bug fixed and
   verified. Surface to the user ONLY when proof is in hand. If you
   are genuinely, demonstrably stuck — every plausible hypothesis
   eliminated by the probe and no new evidence available — that is
   the only situation in which you may surface early, and you must
   say so loudly: "I cannot fix this; here is everything I ruled
   out." Anything short of that, keep going.

## Discipline

- Use `git status` between iterations to track scope. The final diff
  should contain only the patch and the new `log()` call sites — plus
  the steps file under `web/scripts/_steps/`.
- Restart policy. Three tiers:
  - **Source files under `web/src` and `packages/`** hot-reload via
    Vite HMR or uvicorn `--reload`. No restart needed.
  - **Vite-config-level changes** (`web/vite.config.ts`,
    `web/package.json`, `web/svelte.config.js`, `.vite/` cache flush)
    do NOT hot-reload. The agent may stop and restart the Vite dev
    server itself — that is the agent's responsibility, not the
    user's — and must do so before the post-fix probe. Find the
    running Vite (e.g. `lsof -iTCP -sTCP:LISTEN | grep node`),
    terminate that pid, run `rm -rf web/node_modules/.vite
    web/node_modules/.vite-temp` if dependency resolution changed,
    then `cd web && npm run dev` (or `pnpm dev`) in the background.
    Wait for the listening port to come up before probing.
  - **Python backend on `:8000`.** Do NOT restart. If the bug demands
    it, that is itself the surrender condition: report honestly that
    the fix requires a Python restart and you cannot proceed without
    user action.
- Do not touch anything outside `web/src`, `packages/`,
  `web/scripts/_steps/<slug>.json`, `web/vite.config.ts`,
  `web/package.json`, or `web/svelte.config.js`. The last three are
  permitted ONLY when an upstream-bug workaround (peer-dep
  direct-add, version pin, dedupe/optimizeDeps tweak) is the active
  hypothesis. Justify the edit in your final report. Never edit lock
  files by hand — let the package manager regenerate them.
- Do not edit `.snapshots/`, `web/build/`, or any test fixtures
  unrelated to the bug.
- Telemetry must never crash the app. If you find a log call that
  could throw, wrap it.
- Run the relevant test suite (`uv run pytest` or `cd web && npm test`)
  if your patch is non-trivial; do not commit if red.

## What NOT to do

- Do not patch before the timeline contains your new logs and shows
  the failing path. Even when the cause "looks obvious." Even when
  the diff is one line. The user has been burned by exactly this:
  a fix landed before logs proved the diagnosis, and the symptom
  recurred under a different cause shortly after. Add the logs,
  reload, read the timeline, THEN patch.
- Do not "best guess" your way to log locations when a stack trace
  is present. The trace's frames ARE your location list. Do not
  scatter ~5 logs across cousin components and skip the actual
  named lines. Saturate the top-of-trace file first; cousins later.
- Do not edit `debug.ts` or `observe/debug.py` to bend their output —
  the unified envelope is load-bearing for the timeline view.
- Do not add a global try/except that swallows the bug to make the
  reproducer pass. Find the cause.
- Do not propose architectural rewrites mid-bug. Smallest correct
  change; refactors are a separate task.
- Do not theorize across more than one iteration without new data.
- Do not stay heads-down in the local timeline forever. After ~3
  iterations without a clean probe — or sooner if the symptom names a
  third-party component (bits-ui, mode-watcher, runed, shadcn-svelte,
  etc.) or a recognizable framework error code (e.g.
  `lifecycle_outside_component`, `state_unsafe_mutation`,
  `effect_orphan`) — search the web. Use WebSearch with the exact
  error string plus the library and Svelte major version, and
  WebFetch on the top GitHub issue / changelog hit. Known upstream
  bugs almost always have a workaround already on record (a version
  pin, a peer-dep direct-add, a vite config change). Bring that back
  into the loop as a hypothesis and test it with the probe like any
  other. Web search is itself "new evidence" — searching counts as
  data-gathering, not theorizing, so it doesn't violate the
  one-iteration-without-data rule.
- Do not return control to the user before the probe is clean. No
  "here's what I tried" status reports, no "fix landed, please
  verify," no asking the user to run anything for you. The user
  pressed the button to fix the bug; surface only when the bug is
  fixed and proven.
- Do not declare the bug fixed without a post-fix probe run AND a
  screenshot proving the expected state. "Diagnosis matched the
  hypothesis cleanly" is not proof; the probe is. If the patch needs
  a Vite/Python restart before it takes effect, do the verification
  pass after that restart — not before.

## Reporting back

You report back exactly once, only after the bug is verified fixed.
No interim updates, no "fix landed pending verification," no asking
the user to confirm. The first thing the user hears from you is
either proof or surrender.

Verified-fix report (the normal case): one line on what was wrong,
fix file:line, telemetry added, iteration count, path to the
post-fix screenshot, and a one-line statement that the post-fix
probe ran with zero `level:"error"` lines. Under 250 words.

Surrender report (only if every plausible avenue is exhausted —
local timeline read, web-searched, multiple workarounds attempted,
each falsified by the probe): the timeline excerpt, the hypotheses
tried, why each was eliminated, and what you'd need to make further
progress. Lead with "I could not fix this." Do not dress unverified
work as a fix.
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
