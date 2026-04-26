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

**Until a bug is solved, keep adding logs.** No theorizing without data. Use
the project's `log()` helper from [web/src/lib/debug.ts](../../Projects/rubiks-cube-mcp/web/src/lib/debug.ts)
(format: `[class.method] message {data} <epoch-ms> ######`). Flip `DEBUG=true`
in that file when investigating; revert before shipping. Every layer in the
suspect call chain gets at least one log before guessing.
