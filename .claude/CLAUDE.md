# CLAUDE.md

## Language (mandatory)

Do not use "kill" except for the Unix `kill` command. Use stop / end / halt / exit / close / shut down / cancel / interrupt / terminate / abort.

## MANDATE — debug discipline

**Until a bug is solved, keep adding logs.** No theorizing without data.
**No patches before data.** A fix without a pre-fix log slice proving the
hypothesis is a guess, not a fix. Even if the cause looks obvious.

## Guiding principles

- **Run unsupervised** If there is multiple choices that needs to be clarified, decide which is the best course of action, disambiguate, and take it.

Simple, clean, and elegant. We create elegant code. We create elegant user experience.

Default to the lighter thing; justify the heavier one. Two expressions of this:

- **Generalize over specify** (in `.claude/` files): steer the agent toward good judgment rather than forcing a narrow procedure. Write the principle, not the recipe.
- **Simplicity over complexity** (in code and design): prefer clean, elegant solutions. Reach for complexity only when the problem genuinely requires it.

Exceptions are allowed but require a strong reason — a hard constraint, safety issue, or a concrete failure the rule is responding to.

### Stack-trace-first instrumentation

When a stack trace is in hand, instrumentation is not a "best guess"
exercise — it is mechanical. Read the frames top-to-bottom and put a
`log()` at each frame's source line. The trace IS the location list;
do not invent peripheral sites and skip the named ones. In particular:

- The single file at the top of the trace gets **saturated**, not
  sprinkled. Every `$state` declaration, every `$effect` (entry + exit
  + values read), every `$derived`, every prop, every branch, every
  function entry. Aim for one log per ~3 lines of the suspect block.
- Logs go AT the line numbers in the trace, not at parent components
  you suspect "by association." If frame N points at
  `foo.svelte:171`, line 171 (and the surrounding 10 lines) gets
  logs first. Cousins of foo.svelte that aren't in the trace come
  later, if at all.
- For framework / third-party errors (e.g. `lifecycle_outside_component`,
  `state_unsafe_mutation`, `effect_orphan`), log immediately before
  AND immediately after every call into the named library on the path
  the trace shows — that bracket is the only way to localize which
  call into the lib is the failing one.

### No-patch-before-data rule

A fix is not allowed until the timeline shows the failing path with
the new logs in place. If the user pasted a stack trace, the first
action is logs at those lines, not an Edit to "the obvious culprit."
"It's clearly the conditional mount" is a hypothesis, not data. Prove
it with a log line that fires (or fails to fire) at the predicted
moment, then patch. The cost of one extra reload is far less than
the cost of a wrong fix that masks the real cause.

The project has two mirrored helpers, both writing into one timeline at
`$RUBIKS_DATA_DIR/debug.jsonl` (typically `~/.local/share/rubiks-cube-mcp/debug.jsonl`):

- TypeScript: `import { log, logErr } from "$lib/debug"` —
  `log(loc, msg, () => ({...}))` (lazy data factory; zero cost when off).
- Python: `from observe import log, log_err` —
  `log(loc, msg, {...})` or `log("loc", "msg", lambda: {...})`.

Both emit the same JSONL envelope `{ts_ns, src, loc, msg, data}` so a
single `tail -f` (or `jq` filter) shows browser, server, and probe lines
interleaved by timestamp. The TS-side console string format
(`[loc] msg {data} <epoch-ms> ######`) is preserved for human reading.

`DEBUG` is on by default; set `RUBIKS_DEBUG=0` (server) or flip
`DEBUG=false` in `web/src/lib/debug.ts` (client) to silence. Every layer
in the suspect call chain gets at least one log before guessing.

For UI bugs specifically: `/fix-ui-bug "<description>"` invokes the
fix-ui-bug skill which drives Playwright via `web/scripts/probe.mjs`,
fuses the timeline, instruments, patches, and iterates until clean.
