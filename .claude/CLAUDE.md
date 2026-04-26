# CLAUDE.md

## Language (mandatory)

Do not use "kill" except for the Unix `kill` command. Use stop / end / halt / exit / close / shut down / cancel / interrupt / terminate / abort.

## Guiding principles

Simple, clean, and elegant. We create elegant code. We create elegant user experience.

Default to the lighter thing; justify the heavier one. Two expressions of this:

- **Generalize over specify** (in `.claude/` files): steer the agent toward good judgment rather than forcing a narrow procedure. Write the principle, not the recipe.
- **Simplicity over complexity** (in code and design): prefer clean, elegant solutions. Reach for complexity only when the problem genuinely requires it.

Exceptions are allowed but require a strong reason — a hard constraint, safety issue, or a concrete failure the rule is responding to.