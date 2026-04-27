# Tokens (proposed)

Canonical token spec. Every recurring value in the dashboard maps to a token here. Each token has a **purpose contract** — what it is for, what it is *not* for. The goal is twofold: name what we already have, and remove the literals scattered across [app.css](../../web/src/app.css) and component `<style>` blocks.

This is a spec, not a refactor. The migration is the next pass; see [sweep.md](sweep.md) for the backlog this generates.

---

## 0. Naming convention

Two-segment dot names: `category.role`. Implemented as CSS custom properties named `--category-role`. Example: `surface.canvas` → `--surface-canvas`. We are renaming some of the existing tokens; see the delta table at the bottom for the rename map.

---

## 1. Color — surfaces

Five surface steps; purpose-named. (Radix uses 12; we don't need 12 because we have only one accent, no solid-color buttons, and a strict density target. Five carries us with no hover/active collisions.)

| Token | Value (HSL) | For | Not for |
|---|---|---|---|
| `surface.canvas` | `0 0% 10%` | The page background. The thing every other surface sits on. | Component fills. |
| `surface.subtle` | `0 0% 14%` | The default fill of large regions: panels, sidebars, time-strip body. | Hover states. |
| `surface.element` | `0 0% 18%` | Default fill of inset elements: list rows at rest, lhead labels, dialog body, viewport chrome strips. | Page background. |
| `surface.element-hover` | `0 0% 22%` | Hover on any interactive element-surface row or button. | Default state — never sit on this color at rest. |
| `surface.element-active` | `0 0% 26%` *(new)* | Pressed/depressed state, currently expressed by darkening or by accent tint. We need an explicit value. | Selected — selection uses `accent.soft`, not this. |

**Drop the shadcn alias layer.** `--background`, `--card`, `--popover`, `--secondary`, `--muted` (lines 7–27 and 77–97 of [app.css](../../web/src/app.css)) sit alongside our `--surface-*` and create two parallel ways to name the same thing. They also re-bind `--accent` to a *gray* in `.dark`, conflicting with our cyan accent on line 40. **Action:** prune to the surface scale above; map shadcn's `--background` etc. through CSS aliases only where shadcn-svelte primitives need them.

## 2. Color — borders

| Token | Value | For | Not for |
|---|---|---|---|
| `border.subtle` | `0 0% 22%` | The 1px lines between rows in a list, between tracks in the time strip, around the inactive filter chip. Visible but quiet. | Section separations across regions — those are stronger. |
| `border.element` | `0 0% 28%` | The line that separates one *region* from another (top bar bottom, sidebar right, inspector left). | Inside a region. |
| `border.strong` | `0 0% 36%` *(new)* | Reserved for the rare focus/active border on chrome that needs to read. Currently we reach for `accent` for this; sometimes we want a non-state emphasis instead. | Routine outlines. |

`border.subtle` and `surface.element-hover` share `22%` — that is correct: a subtle border disappears against a hover surface, which is the right behavior.

## 3. Color — text

Four text steps. Already well-named; keep.

| Token | Value | For |
|---|---|---|
| `text.primary` | `0 0% 92%` | Default content. Run labels, prompt body, code. |
| `text.secondary` | `0 0% 70%` | Inline metadata, default state of monospace labels in chrome. |
| `text.muted` | `0 0% 50%` | Group titles, ts labels, axis labels, "T+" timestamps. |
| `text.disabled` | `0 0% 35%` | Truly inactive — disabled buttons, group labels above filter rows, separators in chrome. |

## 4. Color — accent

One accent. Cyan. Used for the **live edge**: playhead, focus ring, accent rail on the active row, current-selection emphasis.

| Token | Value | For |
|---|---|---|
| `accent` | `205 90% 60%` | The single non-status accent. |
| `accent.soft` | `205 90% 60% / 0.18` | Background tint for the selected row, current track, etc. |
| `accent.strong` | `205 95% 70%` *(new)* | Reserved for the playhead line itself, where we want it to read above the soft selection tint of the row it's crossing. |

## 5. Color — status

Five statuses; map to lifecycle.

| Token | Value | Meaning |
|---|---|---|
| `status.live` | `195 90% 55%` | Currently running. Distinct from `accent` because *every* live indicator should look the same, regardless of focus. |
| `status.ok` | `140 50% 50%` | Solved / success. |
| `status.warn` | `40 90% 60%` | Abandoned, max_turns, partial. |
| `status.error` | `355 70% 60%` | Errored, failed, destructive action armed. |
| `status.cancel` | `0 0% 55%` | Cancelled — neutral gray, not red. |

## 6. Color — series

Eight perceptual hues for small-multiples encoding (timeline tracks, provider chips, axis labels, future per-agent coloring). Already in [app.css:47-54](../../web/src/app.css). Keep names; rename `--series-N` → `series.N`.

## 7. Color — event kinds

Six oklch hues, one per `RunEvent.kind`. Already in [app.css:60-65](../../web/src/app.css). Keep. Rename `--ev-tool-call` → `event.tool-call`, etc.

## 8. Color — tool accents

Seven oklch hues, one per tool. Already in [app.css:68-74](../../web/src/app.css). **Verdict pending sweep:** this granularity may exceed what users can perceive. Candidates for collapse: `tool.reset` and `tool.end-run` are both "muted brown/yellow" already. See [sweep.md](sweep.md) → "Tool palette" for proposal to reduce to three classes (state-mutating, observational, lifecycle).

## 9. Color — face stickers

Six values currently duplicated in [CubeNet.svelte:10-17](../../web/src/lib/components/cube/CubeNet.svelte), [TimeStrip.svelte:76-79](../../web/src/lib/components/timestrip/TimeStrip.svelte), and `packages/dashboard/src/dashboard/viz.py`. **Promote to tokens.**

| Token | Value | Face |
|---|---|---|
| `face.U` | `#ffffff` | Up |
| `face.R` | `#ff0000` | Right |
| `face.F` | `#00ff00` | Front |
| `face.D` | `#ffff00` | Down |
| `face.L` | `#ffa500` | Left |
| `face.B` | `#0000ff` | Back |
| `face.stroke` | `#222` | Sticker outline (currently a literal in [CubeNet.svelte:31](../../web/src/lib/components/cube/CubeNet.svelte)). |

The Python sibling stays the source of truth for color *values*. The TS side reads the same hex strings via these tokens.

## 10. Color — grid (cube/timeline backgrounds)

Already in [app.css:55-57](../../web/src/app.css). Keep. Rename `--grid-*` → `grid.*`.

| Token | Value | For |
|---|---|---|
| `grid.bg` | `0 0% 12%` | Behind any gridded surface. Currently the time-strip ruler bg and could be the cube panel canvas. |
| `grid.minor` | `0 0% 18%` | The 1px ticks at the small interval (32px in cube panel, 40px in time strip). |
| `grid.major` | `0 0% 24%` | Reserved; not currently used. Apply to every Nth tick if we ever introduce major/minor distinction. |

---

## 11. Space

4-pixel base unit. Half-steps allowed at 2 and 6. Borrowed scale from Tailwind, named for what they're for, not for size.

| Token | Value | For |
|---|---|---|
| `space.hair` | `2px` | Inside-row gaps, fine separators (filter chip's 2px chip-grid gap, run row's row-gap, dash-ins grid row-gap). |
| `space.tight` | `4px` | Inline label/value gap inside a single block, gap between sibling chips. |
| `space.snug` | `6px` | Vertical gap between rows in an inspector group. |
| `space.cozy` | `8px` | Default region padding (top bar, run row right padding, panel padding). |
| `space.loose` | `12px` | Gap between logical groups within a region. |
| `space.wide` | `16px` | Gap between regions, dialog content padding. |
| `space.section` | `24px` | Top padding of the cube stage; reserved for major section breathers. |

Drop everything else: 3px, 5px, 7px, 9px, 10px, 11px do not exist. Where they currently appear (e.g. `padding: 0 9px 0 7px` on filter chip [app.css:435](../../web/src/app.css)), they snap to the nearest grid value.

## 12. Type — size & line-height

Four sizes. Each a multiple of 1px, each line-height a multiple of 4 (4-pixel baseline grid).

| Token | Size / Line-height | For |
|---|---|---|
| `text.xs` | `10px / 14` | Group labels, axis labels (X/Y/Z), filter group label, timestamp captions. |
| `text.sm` | `11px / 16` | Default monospace UI label. Run row metric, verdict, ws-name chevron. |
| `text.md` | `12px / 16` | Body content, dialog body, inspector grid values. |
| `text.lg` | `13px / 20` | Inspector primary labels, run-row label, button-text default. |

**Sizes that disappear:** 9 (axis label, top-bar follow text — promote to 10), 10.5 (run-row age, ws-failed-detail — settle to 10 or 11), 11.5 (run-row label, evname, summary — settle to 11), 12.5 (no clear use — drop).

## 13. Type — weight

Three weights.

| Token | Value | For |
|---|---|---|
| `weight.normal` | `400` | Default. Body, labels. |
| `weight.medium` | `500` | Buttons, primary-row labels in dense lists. |
| `weight.semibold` | `600` | Section headers, the verdict word, the playhead timestamp tag. |

## 14. Type — family

Two families.

| Token | Stack | For |
|---|---|---|
| `font.mono` | `"JetBrains Mono", ui-monospace, monospace` | Timestamps, IDs, labels, code, status words, anything tabular. `font-variant-numeric: tabular-nums slashed-zero` is on by default for this family. |
| `font.sans` | `system-ui, -apple-system, sans-serif` | Prose, button text, dialog body that is not a timestamp/ID. |

**Drift to fix:** [TimeStrip.svelte:486](../../web/src/lib/components/timestrip/TimeStrip.svelte) and [app.css:277](../../web/src/app.css) (run-row) declare a different sans stack (`-apple-system, "Inter", system-ui`). Migrate to `font.sans`.

## 15. Type — letter-spacing

Only one non-default value.

| Token | Value | For |
|---|---|---|
| `tracking.label` | `0.06em` | Uppercase tiny labels — `.dash-filter-label`, the run-row uppercase metric prefixes. Used only with `text.xs` and uppercase. |

## 16. Radius

Three radii. Hard cap at 4.

| Token | Value | For |
|---|---|---|
| `radius.sharp` | `0` | Data surfaces: cube net, time-strip rows, run rows, list items, code blocks. |
| `radius.control` | `2px` | Buttons, chips, inputs, the `.dash-ins .act`, state-thumb borders, hist-bar inset shadow. |
| `radius.panel` | `4px` | Panels, dialogs, popovers, large containers. |

**Drop the shadcn 8 / 12px scale.** `--radius-md`, `--radius-lg`, `--radius-xl` (lines 119–122 of [app.css](../../web/src/app.css)) and the `rounded-lg` Tailwind default on every button (`button.svelte:7`) round over the pro-tool aesthetic. Buttons today inherit `rounded-lg` (8px); they should inherit `radius.control` (2px). This is the single biggest visual delta from the current state.

## 17. Motion — duration

| Token | Value | For |
|---|---|---|
| `motion.snap` | `80ms` | Hover background swaps, focus ring fade-in. |
| `motion.quick` | `120ms` | Slightly longer hovers (chip color tint, scrollbar thumb brighten). |
| `motion.reveal` | `200ms` | Dialog open/close, dropdown menu, accordion expand. |
| `motion.sticker` | `250ms` | Sticker fill swap on the cube net (already 250ms; keep — meaning-change earns the longer duration). |
| `motion.instant` | `0ms` | Scrubber drag, playhead position, click-to-scrub. *Direct manipulation must be free of easing.* |

## 18. Motion — easing

| Token | Value | For |
|---|---|---|
| `ease.out` | `cubic-bezier(0, 0, 0.2, 1)` | Default. Snappy entrance. |
| `ease.in-out` | `cubic-bezier(0.4, 0, 0.2, 1)` | Reserved for back-and-forth (wheel-zoom inertia, scroll-follow lerp). |

## 19. Density — row & chrome heights

Component-level constants. Strict scale.

| Token | Value | For |
|---|---|---|
| `row.compact` | `22px` | Inspector grid rows, run-notes rows, evname row. |
| `row.default` | `24px` | Run row, workspace menu items, top-bar readout (note: 20 today; promote), `.dash-ins .act`. |
| `row.tall` | `28px` | Reserved; not in current use. |
| `row.section` | `32px` | List section headers when we add them. |
| `chrome.topbar` | `33px` | The application top bar. One-off but kept — visually anchored. |
| `chrome.viewport-bar` | `24px` | Cube panel's title strip ("cube view"). |
| `chrome.lhead` | `80px` | Time strip sticky-left label column. |

## 20. Density — cube & timeline geometry

| Token | Value | For |
|---|---|---|
| `cube.cell` | `28` | SVG cell size in [CubeNet.svelte:30](../../web/src/lib/components/cube/CubeNet.svelte). Already a constant; promote to a shared token. |
| `cube.grid-tile` | `32px` | Cube panel background grid spacing. |
| `cube.gizmo` | `42px` | Axis gizmo size. |
| `strip.grid-tile` | `40px` | Time strip background grid spacing. |
| `strip.thumb-w` | `64px` | State-thumbnail width. **Drives** `MIN_PX_PER_EVENT` and `THUMB_WIDTH_PX` constants in [TimeStrip.svelte:50,138](../../web/src/lib/components/timestrip/TimeStrip.svelte). |
| `strip.thumb-h` | `48px` | State-thumbnail height (CubeNet aspect 12:9). |
| `strip.thumb-center` | `calc(strip.thumb-w / -2)` | The `-32px` translateX in [TimeStrip.svelte:572](../../web/src/lib/components/timestrip/TimeStrip.svelte) and [app.css](../../web/src/app.css). Derive, don't repeat. |
| `strip.hist-h` | `36px` | Face histogram row height. |
| `strip.states-h` | `56px` | States row height (= thumb-h + padding × 2). |
| `strip.playback-ms` | `6000` | One full domain plays back in 6s of wall time at 1×. Currently a JS constant; document as a token. |

## 21. Z-index

Adopt a coarse scale. Today: 3 (lhead sticky), 5 (state-thumb hover), 60 (ws-menu) — all literals.

| Token | Value | For |
|---|---|---|
| `z.base` | `0` | Default. |
| `z.raised` | `1` | Slightly above default — playhead body, hist bars over the track grid. |
| `z.sticky` | `10` | Sticky-left lhead column, sticky table headers. |
| `z.popover` | `50` | Workspace menu, tooltip, dropdown menus. |
| `z.dialog` | `100` | Dialog/modal overlay. |
| `z.toast` | `150` | Sonner toasts. |

## 22. Opacity

| Token | Value | For |
|---|---|---|
| `opacity.faint` | `0.30` | Ghost cube net, disabled disclosed content. |
| `opacity.soft` | `0.55` | Histogram bars at rest. |
| `opacity.strong` | `0.85` | Active hover before full bright; gizmo at rest; chip dot dim. |
| `opacity.full` | `1` | Default; rarely declared explicitly. |

---

## 23. Delta table — current → proposed

Highest-blast-radius migrations, top to bottom.

| # | Current state | Proposed | Files affected | Notes |
|---|---|---|---|---|
| 1 | Two parallel color systems: shadcn `--background/--primary/--secondary/--muted/--accent` (lines 7-27, 77-97) coexist with `--surface-*` (lines 30-57). | Keep `--surface-*`. Map shadcn aliases through CSS variables only where shadcn-svelte primitives consume them. | [app.css](../../web/src/app.css), every `bg-primary` / `bg-secondary` / `bg-muted` Tailwind class | The `.dark` redefine of `--accent` to gray (line 90) collides with our cyan `--accent` (line 40) — fix this collision first, it currently masks the bug. |
| 2 | Buttons inherit `rounded-lg` (8px) from shadcn. | Use `radius.control` (2px). | [button.svelte:7](../../web/src/lib/components/ui/button/button.svelte) and every size variant | Single largest visual delta. |
| 3 | `FACE_COLORS` defined in three places (TS, TS, Python). | Token `face.U…face.B`; CubeNet and TimeStrip read from CSS vars; Python continues to own its own copy and the comment in [CubeNet.svelte:1-2](../../web/src/lib/components/cube/CubeNet.svelte) makes the mirror obligation explicit. | [CubeNet.svelte:10-17](../../web/src/lib/components/cube/CubeNet.svelte), [TimeStrip.svelte:76-79](../../web/src/lib/components/timestrip/TimeStrip.svelte) | |
| 4 | Status→color mapping inline as a JS object in [CubePanel.svelte:58-64](../../web/src/lib/components/cube/CubePanel.svelte). | Use `status.*` tokens directly via a tiny helper that returns `var(--status-${kind})`. | [CubePanel.svelte](../../web/src/lib/components/cube/CubePanel.svelte), any future status-rendering site. | |
| 5 | Mixed font stacks: `font-family: -apple-system, "Inter", system-ui, sans-serif` in [TimeStrip.svelte:486](../../web/src/lib/components/timestrip/TimeStrip.svelte) and [app.css:277](../../web/src/app.css). | Single `font.sans` token. | All component `<style>` blocks | |
| 6 | Magic numbers `THUMB_WIDTH_PX=64` ([TimeStrip.svelte:50](../../web/src/lib/components/timestrip/TimeStrip.svelte)), `MIN_PX_PER_EVENT=64` ([:138](../../web/src/lib/components/timestrip/TimeStrip.svelte)), `BASE_PLAYBACK_MS=6000` ([:251](../../web/src/lib/components/timestrip/TimeStrip.svelte)), `LHEAD=80` ([:181](../../web/src/lib/components/timestrip/TimeStrip.svelte)), `transform: translateX(-32px)` ([:572](../../web/src/lib/components/timestrip/TimeStrip.svelte)). | Promote to `strip.thumb-w`, `strip.playback-ms`, `chrome.lhead`, `strip.thumb-center` (derived). | [TimeStrip.svelte](../../web/src/lib/components/timestrip/TimeStrip.svelte) | The 32 = thumb-w/2 relationship is invisible in the code; tokenize it so a thumb-width change auto-propagates. |
| 7 | Filter chip uses 1px border-radius on the swatch ([app.css:462](../../web/src/app.css)) and 11px on the chip ([app.css:442](../../web/src/app.css), making it nearly a pill). | Swatch: `radius.sharp` (0). Chip: `radius.control` (2px). | [app.css:429-497](../../web/src/app.css) | The 11px is a holdover from earlier consumer-pill aesthetic; the chip should be a square-cornered tag. |
| 8 | `border-radius: 6px` for scrollbar thumb ([app.css:149](../../web/src/app.css)). | `radius.control` (2px) — even the scrollbar should be sharp here. | [app.css:147-156](../../web/src/app.css) | |
| 9 | Padding values 7, 9, 10 px appear (filter chip, ws-menu, top-bar readout). | Snap to grid (4 / 6 / 8 / 12). | [app.css](../../web/src/app.css), various components | Inspect for justified exceptions; usually they're not. |
| 10 | Type sizes 9, 10.5, 11.5, 12.5 px in use. | Map to 10 / 11 / 12 / 13. | [app.css](../../web/src/app.css), TimeStrip, CubePanel, run row, run notes | Tabulate every appearance during the actual migration. |
| 11 | `--radius-md`, `--radius-lg`, `--radius-xl` defined as `calc(var(--radius) ± Npx)` ([app.css:119-122](../../web/src/app.css)). | Drop these aliases. Use `radius.sharp` / `radius.control` / `radius.panel` directly. | [app.css](../../web/src/app.css), shadcn-svelte primitives | Some shadcn primitives may need a compat shim. |
| 12 | Z-index literals 3, 5, 60 in scattered places. | Promote to `z.*` scale. | [TimeStrip.svelte](../../web/src/lib/components/timestrip/TimeStrip.svelte), [app.css](../../web/src/app.css) | |
| 13 | Inline `transition: background 80ms ease-out` repeated dozens of times. | `transition: background var(--motion-snap) var(--ease-out)`. | All `<style>` blocks | Cosmetic but dramatically improves grep-ability. |
| 14 | Tool-color granularity (7 distinct hues). | Either keep all 7 (justified by per-tool perception) or collapse to 3 classes. | [app.css:67-74](../../web/src/app.css), TimeStrip span/tools tracks | Decision deferred to sweep entry; data-driven on a real run. |

---

## How this is implemented

The token spec lives here. The CSS implementation lives in `web/src/app.css`. The migration tracks the [sweep.md](sweep.md) backlog. The Python mirror (cube face palette) stays in `packages/dashboard/src/dashboard/viz.py` with a comment pointing at this file.

Whenever a new token is introduced, it appears here first (with a purpose contract). Whenever a literal value would be the second occurrence anywhere, it becomes a token.
