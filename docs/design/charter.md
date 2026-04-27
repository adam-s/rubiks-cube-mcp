# Charter

The aesthetic stance for this dashboard. Principles only; values live in [tokens.md](tokens.md), per-element verdicts in [sweep.md](sweep.md).

This is a **harness for watching a model attempt a Rubik's cube**. The user is a power user — solver author, prompt author, agent author — watching runs unfold at 1× and scrubbing them at 100×. The UI is *evidence on a workbench*, not a product page. Every pixel has a job: encode state, or get out of the way.

---

## 1. Density is the feature

Show more, faster. Reading a run should feel closer to reading a waveform editor than reading a SaaS card grid. Reach for tighter spacing, smaller type, more rows on screen — and only loosen it when an element fails the squint test.

We borrow Blender / After Effects / Resolve, not Notion. The reference is *creative pro tools that respect the user's eyes and time*.

## 2. Surfaces are quiet; data is loud

Surfaces (panels, cards, dialogs, table rows) live in a narrow grayscale band. Color is reserved for **state and identity**: status of a run, kind of an event, face of a sticker. If a surface decides to be colored, it has to justify why its hue encodes information. *No decorative tints. No gradients on backgrounds.* The only gradient on screen today (top bar) earns itself only because it visually anchors the chrome.

## 3. One accent, used sparingly

Cyan `--accent` is the single non-status accent. It marks **the live edge** — playhead, focus ring, active rail, current selection. If a non-status element is reaching for the accent, prove it's pulling user attention to the *now*. Otherwise it goes monochrome.

## 4. Color earns its pixel

For each colored element on screen, ask: *what state would I confuse it with if this color were gone?* If the answer is "none," the color is decorative and goes. Status, severity, face, event-kind, provider, tool, series — those keep their colors. UI chrome doesn't.

## 5. Hierarchy through weight and step, not size

Refactoring UI rule: when something needs to read first, give it a heavier weight or a stronger surface step before reaching for a larger size. Our type scale is small (10–13px). Stretching it for hierarchy bloats vertical space and breaks the grid; a 600-weight 11px label out-reads a 400-weight 13px one without costing a row.

## 6. Sharp corners signal precision

Data surfaces (timeline tracks, cube net, histograms, run rows, list items) are 0px radius. Controls (buttons, chips, inputs) are 2px. Panels and dialogs are 4px. We do not go above 4px. Tailwind's default `rounded-lg` is a consumer-app artifact and is wrong here — buttons currently inherit it; the sweep flags this.

## 7. Motion is functional, not decorative

- **Interactive feedback** (hover, press): 80–120ms ease-out. Snappy, not sluggish.
- **State reveal** (cube sticker change, dialog open): 200ms ease-out. Long enough to perceive.
- **Scrubber and playhead**: 0ms. Direct manipulation must be instant; any easing here reads as lag.
- **Auto-follow during playback**: continuous lerp at RAF rate. *Tracking* is motion; *snapping* is not.

We don't animate things that don't change meaning. No bouncing icons. No fading-in cards on every render.

## 8. Mono for data, sans for prose

Monospace (JetBrains Mono) for: timestamps, IDs, tool names, status words, numeric metrics, code blocks, anything tabular, anything alignment-dependent. System sans for: prose, headings, button text, anything where character widths shouldn't matter. The current drift between system-sans and `-apple-system, "Inter"` in component-scoped styles is a bug.

## 9. The grid is sacred

4-pixel base unit. All spacing values are multiples of 4 (with a single concession at 2 for hairline gaps inside tight groups). Heights are also on the grid: rows are 22 / 24 / 28 / 32. Anything off-grid is justified in a comment or it's a mistake.

## 10. Box-and-grid visual language

We already have a strong unifying motif: the cube net, the timeline tracks, the face histograms, the filter chip swatches, the dopesheet — all express themselves as **small, aligned, grid-locked rectangles**. Lean into this. New elements should ask "could this be a grid of small rectangles?" before reaching for any other pattern. Pills, tabs, and tags are foreign vocabulary; the chip's square swatch is native.

## 11. Tokens are the contract

Every recurring color, size, space, radius, or duration lives in a token. Every component reads tokens. If a component reaches for a literal value, the literal is a bug — even if it happens to render correctly today. Drift between two components describing the same role (status pill, run verdict, event severity) is the actionable signal that a token is missing.

## 12. Build for keyboard parity

Every meaningful interaction has a keyboard route. Space toggles play. Arrows step. Shift-arrows step by 10. Enter commits, Escape cancels, Cmd-K opens the launcher. Density rewards keyboard users; rewarding them is the whole point.

## 13. Dark-only, on purpose

We are dark-only. Light mode is not a missing feature; it's a different aesthetic that doesn't fit this surface. The CSS variables are structured so a light theme could be slotted in later, but it is not a goal. `color-scheme: dark` is a positive declaration, not a default.

## 14. What we don't do

- No blur/glassmorphism. The pixel grid stays sharp.
- No box-shadows on surfaces. Borders carry separation.
- No emoji icons. Lucide line icons only, sized to the row.
- No "approachability" rounding. This is a pro tool.
- No tooltips that say what an icon already says.
- No animations on every render — only on state change.
- No sentence-case headings that should be lowercase tags. Lowercase mono labels are part of the language.

---

## How this charter should be used

A change is *elegant* if it is the simplest implementation that satisfies these principles. When two implementations both work, pick the one that:
- adds fewer tokens
- reaches for fewer colors
- removes a literal
- collapses a duplicate
- shrinks the rendered footprint

When in doubt, look at the time strip — it's the densest, hardest-working surface in the app. Anything that would feel out of place there is suspect anywhere.
