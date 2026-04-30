# CLAUDE.md

## Language (mandatory)

Do not use "kill" except for the Unix `kill` command. Use stop / end /
halt / exit / close / shut down / cancel / interrupt / terminate / abort.

## Tools we don't use

**Do not use `/schedule`.** Don't propose it, don't offer it as a
follow-up, don't reach for it when a task has a natural cadence.
Recurring or future-dated work should be handled inline or by the
user explicitly asking — never by Claude scheduling itself.

## Principles

- **Run unsupervised.** When multiple paths work, pick the best, take it,
  keep going.
- **Default to the lighter thing.** Justify any heavier choice — a hard
  constraint, a safety issue, or a concrete failure the rule is responding
  to.
- **Generalize over specify.** In `.claude/` files: write the principle,
  not the recipe. Recipes age; judgment doesn't.
- **Simplicity over complexity.** In code and design: reach for complexity
  only when the problem genuinely requires it.
- **No holds barred.** Anything in this repo can be changed in service of
  the task. Rewrite tests, delete entire components, rename public APIs,
  restructure modules. There is no backwards compatibility to preserve
  and no external caller to apologize to. If the cleanest path is a
  teardown, take it.

## Discipline

**Don't theorize when reading the code won't tell you the cause.** If
you can see the broken wire from static reading, fix it. When you can't,
the project has a single debug timeline (see § Reference) — use it
before guessing.

**Verify what you changed.** Type-check + unit tests cover what you
thought of, not what you didn't. UI changes need eyes on the running
thing; behavioral changes need `pnpm e2e`. Patches that escape into the
running app earn a regression test before they're called done — not
because tests are mandatory, because *that specific bug* shouldn't return.

**Match the existing vocabulary.** Before reaching for a primitive, find
the nearest sibling already doing the same thing and copy its choice —
icon set, prop shape, class name, density token, motion timing. Caret
and chevron are the same affordance; pick whichever the codebase
already uses and don't introduce a parallel one. New file diverging
from siblings is a smell; if you have a reason, justify it in the diff.

### Stack traces are mechanical

When a stack trace is in hand, instrumentation is not a "best guess"
exercise. The trace IS the location list:

- The single file at the top of the trace gets **saturated**, not
  sprinkled. Every `$state` declaration, every `$effect` (entry + exit
  + values read), every `$derived`, every prop, every branch, every
  function entry. Aim for one log per ~3 lines of the suspect block.
- Logs go AT the line numbers in the trace, not at parent components
  you suspect "by association." Cousins of the named file come later,
  if at all.
- For framework / third-party errors (e.g. `lifecycle_outside_component`,
  `state_unsafe_mutation`, `effect_orphan`), log immediately before AND
  immediately after every call into the named library on the path the
  trace shows — that bracket is the only way to localize which call into
  the library is the failing one.

## Reference

**Project architecture.** `.claude/reference/project-architecture.md`
— packages (`cube`, `mcp_server`, `mcp_control`, `harness`, `observe`,
`dashboard`, `web`), data flow, bring-up commands, defensive rules
(don't leave probe workspaces, don't flood debug.jsonl, don't mock
observe), and the debugging entry points when something doesn't work.

**State & config.** `.claude/reference/state-and-config.md` — how
configuration (env vars, workspace.json) and state (filesystem on the
backend; asset stores + `ui` runes store + localStorage + URL on the
frontend) are organized, and the rules for choosing where a new field
should live.

**Design language.** `.claude/reference/design-language.md` — the
visual idiom (surfaces, tone scale, typography rhythm, density, shared
patterns). Match the existing vocabulary before introducing a new
primitive.

**Debug timeline.** `$RUBIKS_DATA_DIR/debug.jsonl` (typically
`~/.local/share/rubiks-cube-mcp/debug.jsonl`). Mirrored helpers, both
emitting the same `{ts_ns, src, loc, msg, data}` envelope so a single
`tail -f` (or `jq` filter) interleaves browser, server, and probe lines
by timestamp:

- TypeScript: `import { log, logErr } from "$lib/debug"` —
  `log(loc, msg, () => ({...}))` (lazy data factory; zero cost when off).
- Python: `from observe import log, log_err` —
  `log(loc, msg, {...})` or `log("loc", "msg", lambda: {...})`.

The TS-side console string format
(`[loc] msg {data} <epoch-ms> ######`) is preserved for human reading.
`DEBUG` is on by default; set `RUBIKS_DEBUG=0` (server) or flip
`DEBUG=false` in `web/src/lib/debug.ts` (client) to silence.

**`/fix-ui-bug "<description>"`** — drives Playwright via
`web/scripts/probe.mjs`, fuses the timeline, instruments, patches, and
iterates until clean.
