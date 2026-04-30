# Rubik's Cube — Documentation

The cube docs in this project are organized for two audiences
that share one source of truth.

- **You, reading this in the dashboard:** here for context, a
  refresher on cube notation, or a walk-through of the
  beginner method our agents use.
- **The agents we run on this MCP server:** their system prompts
  pull in the same files via `${include:...}` markers, so the
  docs here are literally the docs the agents read.

If you change a page in this section, you change what the
agents see. If the agents do something surprising, this is one
of the places to check.

---

## Where to start

| If you are…                          | Read                                                          |
|--------------------------------------|---------------------------------------------------------------|
| Brand new to cubing                   | [getting-started.md](./getting-started.md), then [glossary.md](./glossary.md) |
| Cube-fluent, want our conventions    | [../shared/notation.md](../shared/notation.md), [../shared/state-format.md](../shared/state-format.md) |
| Want to follow the solving method    | [../shared/solving/00-overview.md](../shared/solving/00-overview.md) and the seven stages it links to |
| Looking up a single algorithm        | [../shared/algorithms.md](../shared/algorithms.md) — the flat reference card |
| Curious how the agents think         | [../ai/agent-playbook.md](../ai/agent-playbook.md), [../ai/escalation.md](../ai/escalation.md), [../ai/progress-score.md](../ai/progress-score.md) |

---

## How the docs are organized

```
docs/rubiks/
├── shared/    — canonical content. Both humans and agents.
│   ├── notation.md
│   ├── mental-model.md
│   ├── state-format.md
│   ├── algorithms.md
│   └── solving/
│       ├── 00-overview.md
│       ├── 01-white-cross.md
│       ├── 02-white-corners.md
│       ├── 03-middle-edges.md
│       ├── 04-yellow-cross.md
│       ├── 05-yellow-corners.md
│       └── 06-permute-last-layer.md
├── ai/        — agent-only meta-guidance (failure modes, hill-climbing rules).
│   ├── agent-playbook.md
│   ├── escalation.md
│   └── progress-score.md
└── human/     — your view: this index, a glossary, a from-zero intro.
    ├── index.md         (you are here)
    ├── getting-started.md
    └── glossary.md
```

The `shared/` tree has no agent-specific or dashboard-specific
language; both audiences read the same words. The `ai/` and
`human/` trees are **wrappers** — small additions of voice for
each audience, with no duplicated content.

---

## How agents consume these docs

Agent prompts in PromptStore include lines like:

```
${include:shared/algorithms.md}
${include:ai/agent-playbook.md}
```

At run time, [`observe.cube_docs.expand()`](../../packages/observe/src/observe/cube_docs.py)
substitutes those markers with the file contents before sending
the prompt to the model. One source, two surfaces, no drift.

---

## Cross-references to project docs

- [../cube-representations.md](../cube-representations.md) — the
  canonical state format & the seven representations our tools
  expose.
- [../mcp-best-practices.md](../mcp-best-practices.md) — design
  notes on the MCP server itself.

---

## Reporting errors

If a diagram is wrong, an algorithm doesn't solve, or the page
implies a fact you can disprove with `apply_moves`: that's a
real bug. Edit the file in `docs/rubiks/` and the agents will
see your fix on the next run.
