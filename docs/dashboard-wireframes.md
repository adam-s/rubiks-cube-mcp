# Dashboard wireframes

UX architecture for the agent + prompt control plane. Each pattern is tagged to its inspiration in [design-references.md](design-references.md). Read alongside the plan in `~/.claude/plans/snuggly-finding-hearth.md`.

## Layout philosophy

A three-column "IDE" shell, like Unity / After Effects / Linear:

- **Left — Sidebar** — Linear inbox + W&B run list + DAW track list. Run-centric, flat, time-grouped.
- **Center — Main pane** — adaptive. Single focused run → rerun.io playback. ≥2 selected runs → DAW multitrack comparison. Library tab open → Storybook-style gallery.
- **Right — Inspector** — Unity inspector + Storybook Controls. Persistent. Reflects whatever is `ui.focused`.

Top bar: project / session / run breadcrumb · Cmd-K (Linear) · connection dot.

## Wireframe 1 — default state, focused run

```text
┌──────────────────────────────────────────────────────────────────────────────────────────────┐
│ TopBar:  default › 1777155225-… › 1777155226-… · ●live          [⌘K] [theme]    [conn ●]    │
├────────────────────┬───────────────────────────────────────────────────────┬─────────────────┤
│ SIDEBAR (280)      │ MAIN (flex-1)                                         │ INSPECTOR (340) │
│                    │                                                       │                 │
│ [+ New run]        │ ┌─── CubeNet ────┐  ┌─── Filmstrip (After Effects) ─┐│ Selected: run   │
│ Active (2) ▾       │ │ U U U U U U U U │  │ ◀ ▢ ▢ ▢ ●━━●━━●━━●  speed:1× ││ ──────────────  │
│  • cube-solver/    │ │ ...             │  └───────────────────────────────┘│ Agent           │
│    haiku · t 3/8   │ └─────────────────┘                                   │  cube-solver-   │
│    [✕ Cancel]      │                                                       │  openai         │
│                    │ ┌─── Trace · span tree (Honeycomb) ──────────────────┐│ Prompt          │
│ ────────────────   │ │ ▼ run_start    agent=cube-solver-openai            ││  cube-solve-    │
│ [Runs] [Library]   │ │   ▼ model_response · t1   stop=tool_use            ││  basic v3 ↗    │
│ Search… ⌘K         │ │     ► tool_call · scramble   d=22                  ││ Provider/Model  │
│ Filters:           │ │   ▼ model_response · t2   "Let me apply U R U' R'" ││  openai/        │
│ [default][demo]    │ │     ► tool_call · apply_moves  d=18                ││  gpt-4o-mini    │
│ [all][live][solved]│ │   ▼ model_response · t3   "Now positioning…"      ││ Status   ●live  │
│ [solved][error]    │ │     ► tool_call · apply_moves  d=14   ◀ here       ││ Turn     3 / 8  │
│ [openai][claude]   │ │   ▶ … 5 more events                                ││ Spent  $0.0010  │
│                    │ │   ▼ run_end   status=live                          ││ Started   2m ago│
│ TODAY              │ └────────────────────────────────────────────────────┘│ ──────────────  │
│ ●live cube-solver  │                                                       │ [▶ Run again]   │
│   "solve it" v3    │ ┌─── Distance · time ────────────────────────────────┐│ [▶ Run sweep…]  │
│   openai gpt-4o-mi │ │ 22 ●─●                                             ││ [✕ Cancel run]  │
│   t 3/8 · $0.0010  │ │     ●─●                                            ││                 │
│ ✓     cube-solver  │ │ 14      ●─●─●─●  ← current                         ││ Run JSONL ↗    │
│   "solve it" v3    │ │  6                                                 ││                 │
│   claude haiku4.5  │ │  0                                                 ││                 │
│   5 turns · $.0014 │ └────────────────────────────────────────────────────┘│                 │
│ ✗     cube-solver  │                                                       │                 │
│   "solve it" v2    │                                                       │                 │
│   openai gpt-5     │                                                       │                 │
│ YESTERDAY          │                                                       │                 │
│  …                 │                                                       │                 │
│ EARLIER            │                                                       │                 │
│  …                 │                                                       │                 │
└────────────────────┴───────────────────────────────────────────────────────┴─────────────────┘
```

Key bits:

- **Filmstrip + scrubber + cube net + trace + distance chart all share a `current_t`.** Click any one, the rest jump. (rerun.io's time-locked multi-pane — the highest-leverage pattern.)
- **Span tree replaces today's flat event list.** `model_response` rows nest the `tool_call`s they spawned. Expand / collapse like Honeycomb. Inline text snippet on the model_response row.
- **Sidebar row** = status icon · agent name · prompt version · provider/model · live indicator · started_at. Project + status + provider chips at top serialize to URL (Linear).
- **Active runs strip** at the very top of sidebar — collapsible, shows in-flight runs with cancel buttons. (DAW transport.)

## Wireframe 2 — Inspector adapts to selection

The Inspector is one column, four flavors keyed off `ui.focused.kind`:

```text
RUN focused             PROMPT focused          AGENT focused           EVENT focused
─────────────           ──────────────          ────────────────        ─────────────
Agent: cube-solver-     Name: cube-solve-       Name: cube-solver-      kind: tool_call
Prompt: …v3             basic                   openai                   tool: apply_moves
Provider: openai        Version: 3 of 5         Kind: solver             ts: 17:54:32.041
Model: gpt-4o-mini      ▼ Versions               Provider: openai         d: 14 → 8
Status: live              v5 14h ago             Model: gpt-4o-mini       latency: 142ms
Turn: 3/8                 v4 2d ago              Tool set: cube           ──────────────
Spent: $0.0010            v3 (current) 4d ago    Prompt: cube-solve-      args:
[▶ Run again]             v2 1w ago              basic v3 ↗               { "moves": "U R U'"}
[▶ Run sweep…]            v1 1w ago               (or any version)        result_state:
[✕ Cancel]              [✏ New version]         Default config:           UUUUUUUFR…
                        [▶ Use in new run]       max_turns 10            ──────────────
                        Body (preview):          budget   $0.05           [Jump to frame]
                        ┌──────────────┐         ──────────────           [Copy facelet]
                        │ Scramble the │         Recent runs (5)
                        │ cube, then…  │         [▶ New run]
                        └──────────────┘         [✏ Edit]
                                                 [⎘ Duplicate]
```

(Unity inspector + Storybook Controls + Postman saved-request panel.)

## Wireframe 3 — Launcher dialog

shadcn `Dialog`. Two modes via a radio at the top.

### Single

```text
┌── New run ────────────────────────────────────────────────[✕]┐
│                                                              │
│  Mode:  [● Single]  [○ Sweep]                                │
│                                                              │
│  Agent:  [ cube-solver-openai           ▼]   ◀ saved agent  │
│          gpt-4o-mini · cube-solve-basic v3                   │
│   …or [+ ad-hoc] (provider/model/prompt fields)              │
│                                                              │
│  Overrides                                                   │
│   Max turns  [ 10 ]                                          │
│   Budget     [ $0.05 ]                                       │
│   Seed       [ 42 ]                                          │
│                                                              │
│  Worst-case estimate: $0.0028                                │
│                                                              │
│                          [ Cancel ]  [ ▶ Launch run ]        │
└──────────────────────────────────────────────────────────────┘
```

### Sweep

```text
│  Mode:  [○ Single]  [● Sweep]                                │
│                                                              │
│  Agent: [cube-solver-openai ▼]                               │
│                                                              │
│  Axes  [+ Add axis]                                          │
│   model:    ⊕ haiku-4-5  ⊕ gpt-4o-mini       [+]            │
│   seed:     ⊕ 1  ⊕ 2  ⊕ 3                    [+]            │
│   prompt:   ⊕ cube-solve-basic v3 ⊕ v4       [+]            │
│                                                              │
│  Preview: 12 runs (2 × 3 × 2)                                │
│  Worst-case total: $0.0336                                   │
│                                                              │
│                          [ Cancel ]  [ ▶ Launch sweep ]      │
```

(W&B sweeps + GitHub Actions matrix + Postman collection runner.)

## Wireframe 4 — Library tab

Sidebar's left-rail tabs flip from Runs to Library (no full-page navigation):

```text
[Runs] [● Library]
──────────────────
Section: [● Prompts] [Agents]

PROMPTS
  cube-solve-basic         v3   ◀ focused; Inspector shows version chain
  cube-solve-stepwise      v1
  orchestrator-iterate     v2   [orchestrator]   ◀ kind tag
  judge-was-it-solved      v1   [critic]

[+ New prompt]


SECTION: AGENTS
  cube-solver-openai       [solver]      gpt-4o-mini
  cube-solver-haiku        [solver]      claude-haiku-4-5
  prompt-tuner             [orchestrator] (later)

[+ New agent]
```

(Postman collections + Figma component library.)

## Wireframe 5 — Comparison view (multi-select runs)

Shift-click runs in sidebar → main switches to a grid:

```text
┌── Compare: 4 runs ───────────────────────────────────────────────┐
│ ┌── haiku · seed=1 ────┐  ┌── haiku · seed=2 ────┐              │
│ │ ✓ solved · 8 turns   │  │ ✗ aband. · 5 turns   │              │
│ │ $0.0012              │  │ $0.0008              │              │
│ │ ▢▢▢●●●●●  d:22→0    │  │ ▢▢●●●     d:22→14   │              │
│ │ "scramble first…"    │  │ "let me try R U R'…" │              │
│ └──────────────────────┘  └──────────────────────┘              │
│ ┌── 4o-mini · seed=1 ──┐  ┌── 4o-mini · seed=2 ──┐              │
│ │ ⏱ max-turns · 10/10  │  │ ✓ solved · 9 turns   │              │
│ └──────────────────────┘  └──────────────────────┘              │
│                                                                  │
│ Distance · time   (overlay)        Solve rate   (bar)            │
│ ┌────────────────────────┐         ┌─────────────────────┐      │
│ │ haiku/1   ●─●─●─●─●─0  │         │ haiku-4-5    50%    │      │
│ │ haiku/2   ●─●─●        │         │ gpt-4o-mini  50%    │      │
│ │ 4o-m/1    ●─●─●─●─●─●  │         └─────────────────────┘      │
│ │ 4o-m/2    ●─●─●─●─●─0  │                                      │
│ └────────────────────────┘                                      │
└──────────────────────────────────────────────────────────────────┘
```

(W&B parallel-coords + DAW multitrack + GitHub Actions matrix view.)

## Interaction model

- **Selection is global.** Clicking anywhere — sidebar row, span in trace, frame in filmstrip, prompt in Library — sets `ui.focused`. Inspector reflects it. URL serializes it.
- **Cmd-K palette** — switch project, jump to run, launch new run, open prompt by name, run sweep. Replaces 80% of navigation chrome.
- **Live and historical use the same surfaces.** A live run is just a run with `ended_ns=null` and a pulsing dot. No separate "active" view — they appear at the top of the same list.
- **Cancel = Esc when run is focused.** `⌫` is reserved for delete (later).
- **Re-run is one click.** From any finished run's Inspector → "Run again" relaunches with the same agent + prompt version. "Run sweep…" pre-fills a sweep dialog from this run's config.

## Component tree (frontend)

```text
+layout.svelte
└── Shell
    ├── TopBar
    ├── Sidebar
    │   ├── ActiveRunsStrip
    │   ├── LaunchButton  → triggers LauncherDialog
    │   ├── Tabs (Runs | Library)
    │   ├── FilterChips
    │   └── RunList | LibraryList
    ├── Main
    │   └── (route based on ui.focused.kind / multi-select size):
    │       ├── RunViewer       (single run focused)
    │       │   ├── CubeNet
    │       │   ├── Filmstrip + Scrubber
    │       │   ├── TraceTree   (span tree)
    │       │   └── DistanceChart
    │       ├── ComparisonView  (≥2 runs selected)
    │       └── EmptyState
    └── Inspector
        └── (route based on ui.focused.kind):
            ├── RunInspector
            ├── PromptInspector
            ├── AgentInspector
            └── EventInspector
```

## What's deliberately minimal in v1

- **No prompt editor** in the Library — only "new version" via a modal that takes the body. Editing is read-only-with-create.
- **No prompt branching / merge** — linear version chain only.
- **No saved Comparison views** — multi-select is ephemeral.
- **No Cmd-K** — defer; chips + URL filters cover the common cases.
- **No reports / pinned dashboards** — defer until data volume justifies it.
- **No orchestrator agent** — data shape supports it (`parent_run_id`); the agent comes later.

## Mapping back to the references

| Surface | Primary reference | Secondary |
|---|---|---|
| Three-column shell | Unity / Unreal | After Effects, Figma |
| Sidebar (run list) | Linear inbox | W&B runs, GitHub Actions list |
| Filter chips → URL | Linear saved views | — |
| Active runs strip | DAW transport | — |
| TraceTree (span tree) | Honeycomb | OpenTelemetry, Datadog APM |
| Filmstrip + scrubber | After Effects | rerun.io |
| Time-locked multi-pane | rerun.io | — |
| Distance chart | W&B metrics | Honeycomb time-series |
| Inspector | Unity inspector | Storybook Controls, Postman |
| Launcher (single) | Storybook Controls | shadcn Dialog |
| Launcher (sweep) | W&B sweeps | GitHub Actions matrix |
| Library (Prompts/Agents) | Postman collections | Figma components |
| Comparison view | W&B parallel-coords | DAW multitrack |
