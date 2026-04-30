# docs/rubiks/

Single source of truth for Rubik's cube notation, conventions,
and solving methodology used by this project. Consumed by:

- **The web dashboard's Docs view** — humans read these files
  rendered as HTML.
- **The Rubik's-cube-solving agents** running on this MCP
  server — their system prompts pull in `${include:...}`
  markers that resolve to files in this tree at run time.
- **Project contributors** — `git`, `cat`, your editor.

One source, three consumers, no drift.

---

## Layout

```
docs/rubiks/
├── README.md                    (you are here)
├── cube-representations.md      Pre-existing: state formats & API surface
├── mcp-best-practices.md        Pre-existing: MCP server design notes
│
├── shared/                      Canonical content. Read by both audiences.
│   ├── notation.md              Move symbols (Singmaster + WCA)
│   ├── mental-model.md          What a face turn does to pieces
│   ├── state-format.md          Facelet string + coordinate map
│   ├── algorithms.md            Flat reference card with BEFORE/AFTER
│   └── solving/
│       ├── 00-overview.md       The seven-stage LBL pipeline
│       ├── 01-white-cross.md
│       ├── 02-white-corners.md
│       ├── 03-middle-edges.md
│       ├── 04-yellow-cross.md
│       ├── 05-yellow-corners.md
│       └── 06-permute-last-layer.md
│
├── ai/                          Agent-facing meta-guidance.
│   ├── agent-playbook.md        Failure modes and how to apply rules
│   ├── escalation.md            What to do when stuck
│   └── progress-score.md        Hill-climbing semantics
│
└── human/                       Dashboard-facing wrappers.
    ├── index.md                 Reader's TOC for the Docs view
    ├── getting-started.md       From-scratch intro to the cube
    └── glossary.md              Plain-English term lookup
```

The `shared/` files contain the actual content; `ai/` and
`human/` are short audience-specific framings that link back
to `shared/`.

---

## Including content into agent prompts

Inside any prompt body in PromptStore, write:

```
${include:shared/algorithms.md}
${include:ai/agent-playbook.md}
${include:shared/solving/02-white-corners.md}
```

At runtime, [`observe.cube_docs.expand()`](../../packages/observe/src/observe/cube_docs.py)
substitutes the marker with the file's contents. The expansion
is recursive (an included file may itself contain
`${include:...}`) up to a depth cap of 4. Path traversal is
rejected.

Use this to keep agent prompts thin (the "context" of the
cube domain) while content evolves in this tree.

---

## Editing rules

- **Match existing voice.** Look at
  [cube-representations.md](./cube-representations.md) — that's
  the house style. Technical, opinionated, table-friendly.
- **Cross-link, don't restate.** When two files would cover
  the same thing, pick one and link. Drift starts the moment
  you copy-paste.
- **Verify algorithms.** Before adding or modifying any
  algorithm, run it through `cube.moves.apply_moves` against a
  known state. ASCII diagrams that don't match what the solver
  produces are bugs.
- **Don't put cube state in commit messages.** Bodies of
  these docs are the place. Commits explain *why* the doc
  changed.

---

## Cross-references

- Python include resolver: [`packages/observe/src/observe/cube_docs.py`](../../packages/observe/src/observe/cube_docs.py)
- Resolver tests: [`tests/observe/test_cube_docs.py`](../../tests/observe/test_cube_docs.py)
- Web dashboard loader: [`web/src/lib/components/docs/docs.ts`](../../web/src/lib/components/docs/docs.ts)
