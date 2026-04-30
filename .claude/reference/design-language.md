# Design language

Visual idiom of the dashboard, written for an agent that needs to make
judgment calls — "does this surface match the rest of the app?" — when
no human is in the loop. Tokens live in [web/src/app.css](../../web/src/app.css);
this file explains *when to reach for which one*. Match before you
introduce a new primitive.

## Voice

The dashboard reads as a **terminal-aesthetic dark panel** —
mono lowercase as the default, dense rows, 1px accent rails, no
decoration that doesn't carry information. Three exceptions:

- **Numeric cells** use `tabular-nums slashed-zero` so columns line up.
- **Italic serif** is reserved for the orchestrator's `model_response`
  text in CoachColumn — it reads as quoted speech, deliberately
  un-mono. Don't reach for serif anywhere else.
- **Sans** (`--font-sans`) appears only in body prose: dialog
  descriptions, hint paragraphs. The dashboard chrome is mono.

## Surfaces

Four levels, each one step "above" the canvas:

| token         | use                                       |
| ------------- | ----------------------------------------- |
| `--surface-0` | App chrome (TopBar, sidebar background)   |
| `--surface-1` | Panel body — the default container fill   |
| `--surface-2` | Hover state, active row in a list         |
| `--surface-3` | Active interactive element (button down)  |

If you're nesting more than two surface levels in one view, you're
probably stacking decoration. Reconsider.

## Borders

| token              | use                                                  |
| ------------------ | ---------------------------------------------------- |
| `--border-soft`    | Column rules, inter-row separators (1px, low contrast) |
| `--border-element` | Interactive borders — buttons, inputs, popover panels |
| `--border-strong`  | Reserved for emphasis; rarely needed                  |

Default to `--border-soft` for structure, `--border-element` for
controls. A control that needs `--border-strong` to be findable is a
contrast problem, not a border problem — fix the surface or the text.

## Tone scale

Status / emphasis colors, escalating left to right:

`--text-muted` → `--text-secondary` → `--text-primary` → `--status-warn` → `--status-error`

`--accent` is parallel — the brand-blue used for selection, focus,
"this is the live thing." `--status-ok` (green) is parallel — for
solved / passing / healthy. Use them sparingly; a UI where everything
is accent or ok-green has lost its signaling vocabulary.

**Canonical example: SpendChip** escalates `text-muted` → `text-secondary`
→ `status-warn` → `status-error` as cumulative spend approaches budget.
This is the pattern for "growing concern." Copy it before inventing
your own.

## Typography rhythm

- **11px mono lowercase** is the default for chrome (rows, headers,
  pills, buttons).
- **10px / 10.5px mono** for secondary metadata (timestamps, hints,
  field-error messages).
- **12px mono** for header titles where they need to read at a glance.
- **Italic serif (Georgia/Times)** for orchestrator speech only —
  `font-family: Georgia, "Times New Roman", serif`.
- **Sans body** for prose paragraphs (dialog descriptions, the wizard's
  sub-copy under mode cards).

`text-transform: lowercase` and `letter-spacing: 0.02em–0.04em` are
the dashboard's signature — apply to short labels, never to body
prose.

## Density

| measurement      | use                                                        |
| ---------------- | ---------------------------------------------------------- |
| `--pane-header`  | 28px — every column header, sub-header, tab strip         |
| Row height       | 24px–28px — list rows, version rows, sidebar items        |
| Row gap          | 1px — never 4/8/12px; the dashboard packs vertically       |
| Column gap       | 8px–12px — between cells in a row                          |
| Padding          | 6–10px horizontal, 4–8px vertical inside controls          |

The HeaderBar + SubHeaderBar rhythm (28+28 = 56px total) is the
canonical column-top treatment. Every column in PromptsView matches
this rhythm so the row of column-tops reads as one continuous strip.
If you mount a column without it, the row breaks visually — bad smell.

## Patterns to match before inventing

The four shared primitives in [web/src/lib/components/ui/](../../web/src/lib/components/ui/):

- **PaneHeader** (`header-bar/`) — 28px column title strip with crumb +
  optional action button. First row of every column.
- **SubHeaderBar** (`sub-header-bar/`) — 28px subheader, optional
  action. Second row of every column. Empty placeholder is OK; the
  rhythm is what matters.
- **Pill** — micro-label (`head`, `auto`, `loop`). Single short noun,
  mono 9.5–10px lowercase.
- **StatsLine** — `runs · pct · cost` cell triplet, tabular-nums.

Plus four motifs that aren't primitives but are repeated everywhere:

- **Spine accent** — 1px rail at the top of each panel column, color
  `--accent` at `--opacity-strong`. Reads as "this column is part of
  the live UI." See [PromptsView.svelte](../../web/src/lib/components/prompts/PromptsView.svelte) and the
  cube panel for the canonical implementations (grep for `.spine`).
- **Active row rail** — 2px vertical rail at row-start, `--accent`,
  visible only when the row is selected. Distinct from the spine
  (horizontal); same color so the user reads them as one selection
  language.
- **Row layout: pick by what the rows mean.** When rows in a list
  share semantic columns and the user reads vertically down a stat
  ("which run cost the most?"), align cells across rows so the
  scanline holds — subgrid against a parent grid with named tracks
  is the canonical tool. The run-row vocabulary
  (`.dash-runrow` / `.dash-run-*`) is the live example. When each
  item is a self-contained two-line block (identity on top, meta on
  the bottom) and cross-row alignment would be incidental, per-row
  layout is lighter and correct — `.dash-list-row-body` in the
  prompt-hub lists is the live example. The principle is "align when
  the eye actually scans down a column"; subgrid is a means, not the
  rule.
- **Element-cropped popover content** — search input + list rows +
  optional separator + synthetic action row. AgentPicker is the
  canonical implementation; reuse the row class names if you build
  another picker (`row`, `row-name`, `row-meta`, `create-row`).

## Motion

- **80ms ease-out** is the default transition for `background`,
  `border-color`, `color`, `opacity`. Tooltip-fast.
- **120ms** for state transitions that move geometry (popover open,
  drawer slide).
- **No decorative animation.** No bounces, no shimmers, no
  multi-second fades. The dashboard's only "alive" motion is the
  pulsing dot + "live" pip on the active iteration in CoachColumn.

If you find yourself reaching for keyframes, ask whether the user
actually needs the motion or whether you're filling silence.

## What this file is not

- Not a token reference. The tokens are in [web/src/app.css](../../web/src/app.css)
  and validated by [web/e2e/design-tokens.spec.ts](../../web/e2e/design-tokens.spec.ts).
- Not a component catalog. The components are in
  [web/src/lib/components/ui/](../../web/src/lib/components/ui/) — read them, don't
  reinvent.
- Not exhaustive. When a judgment call comes up that this file
  doesn't answer, the rule is the same as CLAUDE.md: find the
  nearest sibling already doing the thing, copy its choice, don't
  introduce a parallel idiom.
