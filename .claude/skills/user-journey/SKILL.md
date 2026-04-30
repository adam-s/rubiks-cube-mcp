---
name: user-journey
description: Walk one cold-state user journey end-to-end against the running dashboard, find every functional bug AND intuitiveness gap, fix the functional ones with destructive freedom, and pin a regression so each fix is durable. Use when the user says "user journey", "walk through X", "qa pass on Y", "is the dashboard ready for humans", or before putting the dashboard in front of a real user.
---

# user-journey

A first-time human's experience of the dashboard is the only acceptance
test that matters. This skill walks one journey at a time the way a
real user would, fuses the Python + browser + probe timeline into a
single triage view, separates **functional bugs** (fix now) from **UX
intuitiveness gaps** (defer to design pass) from **architectural
smells** (defer to a red-team-review cluster), and leaves behind a
pinned regression for every fix that escaped to runtime.

The discipline of CLAUDE.md applies: don't theorize past what the code
will tell you, default to the lighter fix, refactor destructively
across all call sites when the smell is real (no backwards-compat
shims), and verify by running the journey clean back-to-back.

## When to invoke

- The user wants to know whether the dashboard is ready for humans
- A specific journey is in question ("the wizard", "the timeline
  scrub", "deep-link recovery")
- After a non-trivial UI/dashboard change, before merging
- As the recurring loop in a multi-journey QA push (run once per
  journey)

## Pre-flight (one-time per session)

The journey is run against an **isolated** backend so the user's real
data dir is never touched and journeys are reproducible from cold.

1. **Scratch data dir.** `RUBIKS_DATA_DIR=/tmp/rubiks-journey-$$` —
   anything under it is throwaway. Do NOT reuse the user's default
   `~/.local/share/rubiks-cube-mcp`.
2. **Backend on a non-default port.** The user may have `make serve`
   on :8000 already; bind the journey backend to a free port (e.g.
   :8770). Run from the **repo root** so `dashboard.app:app`'s
   `WEB_BUILD` resolves correctly — starting uvicorn from `web/`
   silently mounts an empty static dir and every `goto /` returns
   404. Use `--reload --reload-dir packages` so Python edits are
   picked up across journeys without the web bundle reload churning.
3. **Web bundle vs probe loop.** uvicorn serves `web/build/` —
   pre-compiled. Edits to `.svelte` files do NOT reach the running
   probe until `pnpm build` (or `make build-web`) finishes. After
   any frontend fix, rebuild before re-probing. If you need a tighter
   loop, run vite dev (`make dev-web`) on :5173 and probe through it
   instead — Vite hot-reloads on save.
4. **Healthcheck.** `until curl -fsS .../healthz; do sleep 0.2; done` —
   probe.mjs's preflight is shouty but a clean wait keeps the timeline
   readable.

When the journey ends or the session does, halt the backend
(`pkill -f 'uvicorn dashboard.app:app --port <PORT>'`) and remove the
scratch dir. Keep the screenshot trail under `web/scripts/_steps/` for
later review.

## The loop (per journey)

### 1. Walk it as the user would

Author one probe step file per journey at
`web/scripts/_steps/journey<N>-<slug>.json`. The shape is the
existing repo convention — JSON array of `{goto|click|fill|waitFor|
evaluate|screenshot|sleep}` consumed by `web/scripts/probe.mjs`. Two
disciplines to hold:

- **Beat the journey, not the test ids.** First step is a real `goto`,
  last step is a real outcome (run focused, prompt saved, workspace
  switched). Test ids exist to make assertions, not to skip the user's
  path. If a step needs a selector that doesn't exist yet, that's a
  finding — surface it.
- **Capture state, not just clicks.** Bracket each major beat with an
  `evaluate` that pulls the relevant DOM/store/network state into the
  timeline. `evaluate` lets you read whatever you need —
  `document.querySelector(...).getBoundingClientRect()`, store
  contents, `await fetch('/api/...')` — the result lands in
  `debug.jsonl` next to the click that caused it.

Run with `--intercept-network` (so `/api/*` request/response bodies
land in the timeline) and `--out=/tmp/journey<N>-probe.jsonl` so
stdout stays clean. Headless by default; switch to `--headed` only
when you need eyes on motion or a focus glitch.

### 1b. Read each screenshot back

Probe screenshots are not just artifacts for the design pass — read
each one as a vision input the moment it lands and triage what it
shows alongside the timeline. Console + network errors catch
*broken wires*; vision catches *wrong-looking surfaces* — misaligned
cells, wrong tone, cut-off text, a button covered by a tooltip — that
no log will report.

For each beat in your step file:

1. Capture an element-scoped screenshot (`{ "screenshot": {
   "selector": "[data-testid=…]", "padding": 16, "path": "…" } }`).
   `fullPage: true` only when the surface exceeds the viewport.
2. Use the Read tool on the resulting file — the image returns as a
   vision input.
3. Compare against [.claude/reference/design-language.md](../../reference/design-language.md):
   does the surface match the dashboard's idiom (density, tone scale,
   typography rhythm, spine accent, subgrid alignment)?
4. Mismatches that *break* the feature (a covered button, a tooltip
   pointing at empty space, a popover that escapes its panel) are
   **functional bugs** — fix in this journey. Pure visual mismatches
   (wrong tone shade, slightly off padding) are **UX gaps** — list
   for `/design-critique`.

Reading screenshots is not optional. A journey that's clean in the
timeline but visually broken still ships a broken dashboard.

### 2. Triage the timeline

Three filters, in order:

1. **Hard errors** — `jq -c 'select(.level=="error")'` on the probe
   output AND on `$RUBIKS_DATA_DIR/debug.jsonl`. Any pageerror,
   probe-step error, or backend exception goes here.
2. **Network 4xx/5xx** —
   `jq -c 'select(.src=="net" and .data.status >= 400)'`. Even a
   "harmless" 404 in the launch→focus race is noise that lands in the
   user's devtools as a red error line.
3. **Console errors** —
   `jq -c 'select(.src=="ts" and .msg=="error")'`. Browser-emitted
   `console.error` lines (resource-load failures, framework
   warnings) — same standard as #2.

The bar isn't "no exceptions thrown" — it's **zero red lines**, in
both browser console and the unified timeline. If the user can pop
DevTools and see anger, fix it.

### 3. Decide per finding

Sort each finding into exactly one bucket:

- **Functional bug** — a click does the wrong thing, an API contract
  is violated, state cascades incorrectly, a regression appeared.
  → Fix in this journey.
- **UX intuitiveness gap** — copy is confusing, empty state lacks a
  CTA, default value is wrong-for-most-users, focus order is weird.
  → List for the post-pass `/design-critique` batch. Don't fix piecemeal.
- **Architectural smell touching multiple journeys** — same root
  cause shows up in journey N and likely in N+k (e.g. socket
  lifecycle owned by the wrong component, optimistic polling that
  always 404s once before settling). → Park at the next
  `/red-team-review` checkpoint. Note the cluster.

When in doubt: a single-journey symptom with a clear local cause is
functional; a symptom you can predict will recur in the next two
journeys is architectural.

### 4. Fix with destructive freedom

For functional bugs: refactor across all call sites, no
backwards-compat shims. The surface area changes; the wire format,
the store API, the URL contract — all fair game when the existing
shape is the bug. Match the existing vocabulary (icon set, prop
shape, density token, motion timing) before introducing a new
primitive — see CLAUDE.md.

If the bug has a clear root cause from static reading, fix it
directly. If it doesn't, hand it to `/fix-ui-bug` rather than
guessing — that skill enforces the
reproduce→instrument→patch→re-test discipline so you don't waste a
loop on speculation.

### 5. Pin the regression

Every fix that escaped to runtime earns a regression test. **Fewer is
fine; one per failure mode is the floor.** The pyramid for this
project, in order of preference:

- **Backend pytest** if the wire shape or service logic was wrong —
  fastest, most deterministic. Add to the file that already covers
  the surface (e.g. `tests/dashboard/test_api.py` for HTTP contracts,
  `tests/dashboard/test_services.py` for service-layer units).
- **Playwright e2e** if the bug only manifests through the rendered
  UI (focus, reactivity, dialog flow, URL hydration). Add to an
  existing spec that covers the same surface — don't create a new
  file per bug. The harness at `web/playwright.config.ts` already
  spins up its own isolated backend.
- **Browser unit (vitest)** only if the logic is purely client-side
  and reactivity-free.

Name the test after the failure mode, not the fix. Lead the test body
with a comment that says what the pre-fix bug looked like — future
maintainers should be able to read just the comment and know what
this guards.

### 6. Sign-off gate

Don't move to the next journey until all four are green, in order:

- Re-run the probe: zero `level:"error"` lines in
  `debug.jsonl` and the probe JSONL, zero console-error lines, zero
  4xx/5xx on `/api/*`. Re-using the same probe step file is the
  point — if it was right the first time, the second time will be
  too.
- New regression test passes. The relevant pytest file and/or e2e
  spec runs green.
- `make verify-ui` (the layout-health audit) clean — catches CSS
  plumbing regressions across the snapshot grid.
- Working tree shows only the files you intended to touch.

## Cross-journey rhythm

Run the journeys cold→warm so each one builds on the last (cold open
→ create workspace → wizard launch → realtime watch → scrub →
notes → sidebar → prompts → version → sweep → deep-link → workspace
switch). Between clusters, hit a checkpoint:

- After the realtime cluster (~journey 4): `/red-team-review` on
  `packages/dashboard/realtime.py`,
  `web/src/lib/realtime/socket.svelte.ts`,
  `packages/observe/run_index.py`. Apply the architectural fixes
  parked in earlier journeys here, all at once, with a single
  refactor.
- After the prompts/CRUD cluster (~journey 9): `/red-team-review` on
  `packages/observe/{prompts,workspaces,writer,locks}.py` —
  `put`/`list`/`get` atomicity and head-pointer semantics.
- After all journeys: `/red-team-tests` to audit the regressions you
  added, then `/red-team-mutation` to grade whether they actually
  catch regressions, then `/design-critique` for the intuitiveness
  pass.

## Recurring smells worth probing for early

Two patterns have already shown up in multiple journeys. If a probe
hits one, jump on it — they're cheap to fix and the regression test
writes itself.

- **PUT-with-Pydantic-defaults silent clobber.** A FastAPI endpoint
  declares its body schema with all-fields-defaulted (e.g.
  `label: str = ""`, `tags: list[X] = []`). The frontend sends a
  partial (`{ tags: [...] }`). Pydantic fills the missing fields with
  defaults, the route writes them, and the user's other state is
  silently destroyed. The local component state masks it until a
  reload. **Smell signature:** an asset's GET shows fields you didn't
  touch turning into empty strings / empty arrays / null after an
  unrelated edit. **Fixes, in order of preference:** (1) tighten the
  TS type so callers must pass the full record, (2) make the
  Pydantic schema PATCH-style (Optional + "absent = don't change"),
  (3) split the route into create vs. update so each has its own
  contract.
- **Launch→focus warmup race emitting browser console.error.** A
  POST that registers a long-running task (run, sweep, anything that
  spawns a subprocess) returns the new id BEFORE the task has flushed
  its first event to disk. The frontend optimistically focuses the
  new id and starts polling read endpoints (`/summary`, `/notes`,
  `/state`) inside a ~30–500ms window where the file legitimately
  doesn't exist yet. Each 404 is logged by the BROWSER as
  `console.error` no matter how gracefully the JS handles it, so
  every successful launch lights up DevTools with red lines that
  look like a broken dashboard. **Fix:** when the read endpoint
  finds no file on disk but the resource IS in the in-memory
  registry, return 200 with a stub body that signals "starting".
  Frontend keeps polling until the real data lands; browser logs
  zero errors. The genuine stale-URL case (no file AND no registry
  entry) still 404s so existing self-heal flows still fire.
- **POST-as-upsert masquerading as create.** The HTTP verb is `POST`
  (conventionally "make new") but the implementation is `store.put`
  which merges on existing. A duplicate id returns 200, the dialog
  closes, and the user thinks they created a fresh record when they
  actually got the existing one re-selected. **Fix:** make the create
  endpoint refuse on existing id (`409 Conflict`), and wire the
  dialog to display the error instead of closing. The store's `put`
  stays for the genuine upsert case (e.g. `ensure` bootstrap paths)
  but is no longer the route handler.

Both smells are forms of "silent overwrite under a verb that
shouldn't overwrite." When you see one, walk the other endpoints with
the same shape — the bug almost always recurs.

## What NOT to do

- **Don't fix a UX gap inline.** Cataloging is the right move; piecemeal
  copy/layout edits create churn that obscures the real bugs and
  fights the design pass that comes later.
- **Don't add a regression test that passes today by accident.** A
  test that asserts "the page renders" without asserting the specific
  failure mode is theatre. Lead with the failure shape — what would
  have to be true for the test to start failing again.
- **Don't fix a single symptom of a cluster.** If the same cause will
  recur in two more journeys, parking it for the checkpoint and
  fixing it once is faster and the diff is cleaner.
- **Don't skip the cold-state reset.** Bugs that only appear with no
  prior data — empty workspace lists, missing prompts, fresh URL
  hydration — are exactly what humans hit on first contact and what
  warm-state QA can't see.

## Outputs

- `web/scripts/_steps/journey<N>-<slug>.json` — the probe step file,
  re-runnable as the journey's living reproducer.
- `web/scripts/_steps/journey<N>-*.png` — beat-by-beat screenshots,
  useful for the design-critique pass and as PR review artifacts.
- New tests in `tests/dashboard/`, `tests/observe/`, or `web/e2e/`,
  named after the failure mode they pin.
- A short status note per journey: PASS / FAIL / DEFERRED, with the
  parked findings linked to the upcoming checkpoint.
