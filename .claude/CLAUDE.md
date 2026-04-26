# CLAUDE.md

## Language (mandatory)

Do not use "kill" except for the Unix `kill` command. Use stop / end / halt / exit / close / shut down / cancel / interrupt / terminate / abort.

## Guiding principles

Simple, clean, and elegant. We create elegant code. We create elegant user experience.

Default to the lighter thing; justify the heavier one. Two expressions of this:

- **Generalize over specify** (in `.claude/` files): steer the agent toward good judgment rather than forcing a narrow procedure. Write the principle, not the recipe.
- **Simplicity over complexity** (in code and design): prefer clean, elegant solutions. Reach for complexity only when the problem genuinely requires it.

Exceptions are allowed but require a strong reason — a hard constraint, safety issue, or a concrete failure the rule is responding to.

## MANDATE — debug discipline

**Until a bug is solved, keep adding logs.** No theorizing without data.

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
