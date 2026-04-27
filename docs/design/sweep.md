# Sweep journal

One entry per atom and per system, scored against the rubric defined in [the plan](/.claude/plans/let-s-do-a-sweep-agile-muffin.md). This is the backlog the follow-up implementation pass will work from. Tokens referenced here are defined in [tokens.md](tokens.md). Principles invoked are from [charter.md](charter.md).

Per-entry rubric (one-line answers):

1. **Purpose** — what is this for?
2. **Tokens** — canonical or local?
3. **Density** — on-grid?
4. **Type** — size/weight/family appropriate?
5. **Color** — every color earning its pixel?
6. **State** — hover/focus/active/disabled defined and consistent?
7. **Motion** — appropriate or absent on purpose?
8. **Duplication** — canonical implementation?

Verdict legend: `keep` / `refine` / `replace` / `delete`.

---

## Backlog summary

Counts and sequencing for the implementation pass that follows this sweep. Order is by blast radius — foundation first, atoms next, domain after, systems last (they consume the lower layers). Within a tier, order is by ratio of churn-to-payoff.

| Tier | keep | refine | replace | delete | total |
|---|---:|---:|---:|---:|---:|
| 0 — Foundation | 1 | 6 | 1 | 1 | 9 |
| 1 — Atoms | 5 | 4 | 2 | 0 | 11 |
| 2 — Domain | 3 | 7 | 0 | 0 | 10 |
| 3 — Systems | 0 | 7 | 0 | 0 | 7 |
| 4 — App | 1 | 2 | 0 | 0 | 3 |
| **Total** | **10** | **26** | **3** | **1** | **40** |

**Top 8 highest-leverage items, in order:**

1. **Resolve the `--accent` collision** ([app.css:40](../../web/src/app.css) vs [app.css:90](../../web/src/app.css)). Two definitions, opposite intent. Cosmetic risk masks real bugs. Foundation §1.
2. **Buttons stop looking consumer.** Migrate `rounded-lg` → `radius.control` (2px). Atoms §1. *Single most visible delta in the whole sweep.*
3. **Promote `FACE_COLORS` and the status→color map to tokens.** Three duplicate definitions today. Domain §5, §6.
4. **Drop the shadcn alias layer for our own semantic tokens** (or shim it). The dual `--background/--card/--popover` × `--surface-*` system is the source of most "two ways to do the same thing." Foundation §1.
5. **Tokenize `strip.thumb-w` and derive translate.** Replace the unlinked `64` and `-32` literals in TimeStrip with one token + one calc. Domain §9.
6. **Stop using Tailwind arbitrary-bracket values as inline style** in TraceTree. Move to a scoped `<style>` that reads tokens. Systems §5.
7. **Lock the type scale at 4 sizes.** Drop 9 / 10.5 / 11.5 / 12.5 px. Foundation §3.
8. **Wire Cmd-K to open the launcher.** Density rewards keyboard; it should be reachable without the mouse. App §4.

Items further down the list are detailed below; treat the full sweep as the source of truth, this summary as a quick orientation.

---

## 0. Foundation

### 0.1 Token system, top-level structure

- Purpose: canonical naming for color, type, space, radius, motion, density.
- Tokens: present, but two parallel systems (shadcn defaults + `--surface-*`).
- Density / type / color / motion: see specific rows below.
- Duplication: `--accent` defined twice with conflicting values ([app.css:40](../../web/src/app.css) cyan vs [app.css:90](../../web/src/app.css) gray).

**Verdict:** `refine`.
**Recommendation:** Adopt [tokens.md](tokens.md) as the spec; collapse the shadcn aliases into CSS variables that bridge to our names where shadcn-svelte primitives need them. Resolve the `--accent` collision first; that is currently a real bug.

### 0.2 Color — surfaces

- Five purposes covered today (`surface-0…3` + a missing element-active step).
- Borders subtle / hard exist; no `border.strong`.
- Text 4 steps; well-sized (92/70/50/35).

**Verdict:** `refine`. **Recommendation:** Add `surface.element-active` (26%) and `border.strong` (36%) per [tokens.md §1, §2](tokens.md). These plug holes that components currently work around with ad-hoc `accent`-tints.

### 0.3 Color — status, series, event, tool, face, grid

- Status / series / grid: well-named, consistent use.
- Event-kind / tool: oklch values; one suspect (tool palette granularity, see Domain §6).
- Face: literal duplication in three files.

**Verdict:** `refine` (consolidate face palette to tokens; review tool palette).

### 0.4 Type — families

- Two stacks declared in different places: `system-ui, -apple-system, sans-serif` ([app.css:132](../../web/src/app.css)) and `-apple-system, "Inter", system-ui, sans-serif` ([TimeStrip.svelte:486](../../web/src/lib/components/timestrip/TimeStrip.svelte), [app.css:277](../../web/src/app.css) for run-row).
- Mono is consistent: `JetBrains Mono`.

**Verdict:** `refine`. **Recommendation:** Single `font.sans` and `font.mono` token; replace every literal stack.

### 0.5 Type — sizes

- Sizes in active use: 9, 10, 10.5, 11, 11.5, 12, 12.5, 13. Eight effective sizes.
- Most components default to 11 or 12 mono.

**Verdict:** `refine`. **Recommendation:** Drop 9 / 10.5 / 11.5 / 12.5. Map to the four `text.xs/sm/md/lg` per [tokens.md §12](tokens.md). Where 9px appears (axis labels, `.dash-follow` 10px uppercase, ws-failed-detail 10.5px), promote to 10. Where 11.5px appears (run-row label, evname, summary, trace rows), settle to 11.

### 0.6 Spacing scale

- Lots of off-grid values: `padding: 0 9px 0 7px` ([app.css:435](../../web/src/app.css), filter chip), `padding: 4px 10px` ([app.css:565](../../web/src/app.css), ws-error), `padding: 8px 10px` ([app.css:382](../../web/src/app.css), filter row).

**Verdict:** `refine`. **Recommendation:** Snap to 4-pt grid per [tokens.md §11](tokens.md). 7→6 or 8, 9→8, 10→8 or 12.

### 0.7 Radius scale

- Defined: `--radius: 0.5rem` (8px) plus `--radius-sm/md/lg/xl` aliases. `rounded-lg` is the default for buttons and inputs; `rounded-xl` for cards and dialogs.
- Elsewhere: 2px (state-thumb, `.dash-ins .act`), 1px (filter chip swatch, hist-bar), 11px (filter chip), 6px (scrollbar thumb), 3px (ws-retry).

**Verdict:** `replace`. **Recommendation:** Drop the 8/12px Tailwind defaults; collapse to `radius.sharp / .control / .panel` per [tokens.md §16](tokens.md). The 11px filter chip is the loudest pill in the dashboard and contradicts the box-and-grid charter principle.

### 0.8 Motion

- 80ms ease-out is the dominant transition. 100ms on filter chip color changes. 250ms on cube sticker. 200ms on bits-ui dialog.
- Scrubber and playhead correctly have no transition (instant feedback).
- Auto-follow lerp at 0.2/frame is well-tuned.

**Verdict:** `keep`. **Recommendation:** Document existing values as `motion.snap / .quick / .reveal / .sticker / .instant` per [tokens.md §17](tokens.md); replace literals.

### 0.9 Scrollbar styling

- Cross-browser dark scrollbar with hover brighten, color-scheme: dark, transitions ([app.css:135-156](../../web/src/app.css)).
- Border-radius 6px on thumb is the only off-scale value.

**Verdict:** `keep` (with tiny refine). **Recommendation:** Change thumb radius 6→2 (`radius.control`). The whole scrollbar treatment is genuinely good and rare.

---

## 1. Atoms

### 1.1 Button ([button.svelte](../../web/src/lib/components/ui/button/button.svelte))

- Purpose: every clickable affordance with a label or icon.
- Tokens: shadcn (`primary`, `secondary`, `muted`, `destructive`); not our `surface.*` / `accent`.
- Density: `h-8` default, `h-7` sm, `h-9` lg. The 1px difference between default and lg has no practical effect.
- Type: `text-sm` (14px) — too large for the rest of the dashboard's 11–12px world. Buttons should match dialog body.
- Color: outline variant has special dark-mode bg; ghost is reasonable; default is `bg-primary` which in `.dark` is white-on-dark, jarring.
- State: focus-visible ring + active translate-y are good. Hover for secondary uses `/80` opacity — fine.
- Motion: default `transition-all` is broad; should be `transition: background var(--motion-snap)` only.
- Duplication: not a fork, but the variant×size matrix has more cells than we use.

**Verdict:** `replace` (styling, not API). **Recommendation:** Rewrite the variant table to read from our tokens:
- radius `radius.control` (2px), not `rounded-lg`
- text size `text.lg` (13px)
- heights 24 / 22 / 28 (default / sm / lg) instead of 32 / 28 / 36
- variants: collapse to `default / secondary / ghost / destructive / link` (drop `outline` — it's near-identical to `secondary`)
- sizes: collapse to `default / sm / icon / icon-sm` (drop `xs`, `lg`, `icon-xs`, `icon-lg`)

### 1.2 Badge ([badge.svelte](../../web/src/lib/components/ui/badge/badge.svelte))

- Purpose: tiny status / metadata tag.
- Tokens: shadcn variants.
- Density: `h-5 px-2 py-0.5` — fine.
- Type: `text-xs` (12px).
- Color: `rounded-4xl` (≥16px = full pill).
- State: hover only on `<a>` variants — limiting.

**Verdict:** `replace`. **Recommendation:** Box-shaped tag, not pill: `radius.control`. Variants map to `surface.element / status.* / accent`. This will visually unify with the filter chip's swatch language (charter §10).

### 1.3 Input ([input.svelte](../../web/src/lib/components/ui/input/input.svelte))

- Purpose: any text input.
- Tokens: shadcn (`border-input`, `bg-input/30`).
- Density: `h-8`, `px-2.5 py-1`.
- Type: `text-base md:text-sm` — desktop will see 14px; we want 12.
- Color: `dark:bg-input/30` works visually but is not a real surface step.
- State: focus-visible ring + aria-invalid state — good.
- Motion: `transition-colors`.

**Verdict:** `refine`. **Recommendation:** Use `surface.element` background, `border.element`, `radius.control`, `text.md`, `h-7` (28px). Drop the responsive size bump.

### 1.4 Card ([card.svelte](../../web/src/lib/components/ui/card/card.svelte))

- Purpose: grouped block of inspector content.
- Tokens: shadcn.
- Density: `gap-4 py-4` and a `data-size="sm"` variant with `gap-3 py-3`.
- Type: `text-sm` baseline.
- Color: `bg-card` + 1px `ring-foreground/10` ring.
- State: none (decorative container).
- Motion: none.

**Verdict:** `refine`. **Recommendation:** `radius.panel` (4px) instead of `rounded-xl`; `surface.element` background with `border.subtle` 1px instead of ring; `space.cozy` (8px) gap; `text.md` for body.

### 1.5 Dialog ([dialog-content.svelte](../../web/src/lib/components/ui/dialog/dialog-content.svelte))

- Purpose: modal — workspace ops, launcher, prompt/agent edit, compare.
- Tokens: shadcn `bg-popover`.
- Density: `gap-4 p-4` (`space.wide` × 2) — appropriate for breathing room in modals.
- Type: `text-sm` (14px).
- Color: same `ring-foreground/10` ring as card.
- State: animation `data-open:zoom-in-95 fade-in-0` over 100ms.
- Motion: 100ms zoom + fade — snappy, good.
- Duplication: each specific dialog wraps this with its own form chrome.

**Verdict:** `refine`. **Recommendation:** `radius.panel` (4px) instead of `rounded-xl`; `surface.subtle` for body, `border.element` 1px instead of ring; close-button uses `icon-sm` ghost (already does, good). Keep the 100ms animation as `motion.quick`-ish; it earns its short duration.

### 1.6 Tooltip — `keep`. (Cursory review; trust shape.)

### 1.7 Separator — `keep`. (1px line; trivial.)

### 1.8 Scroll-area — `keep`. (Headless wrapper; defers to native scrollbars now styled in app.css.)

### 1.9 Resizable — `keep`. (Used only via Shell composition currently; if Shell adopts pane-resize, revisit chrome.)

### 1.10 Sonner toast — `refine`. **Recommendation:** Confirm dark theme reads `surface.element / border.element / text.primary`; default Sonner styling tends to drift consumer-bright.

### 1.11 Collapsible — `keep`. (Used only as a primitive.)

---

## 2. Domain elements

### 2.1 Filter chip ([FilterChips.svelte](../../web/src/lib/components/sidebar/FilterChips.svelte) + [app.css:429-497](../../web/src/app.css))

- Purpose: toggle a status / provider filter on the sidebar list.
- Tokens: uses status / series tokens for `--chip-color` mapping. ✓
- Density: 22px height, 2-col grid, 4px gap. ✓ on grid.
- Type: 11px mono (close to `text.sm`). ✓
- Color: monochrome at rest, swatch + tint at active. ✓ Charter-aligned.
- State: rest / hover / active / pressed (translate-y) — full state model. ✓
- Motion: 80–100ms (`motion.snap` / `motion.quick`).
- Duplication: not duplicated; a strong canonical pattern.

**Findings:** `border-radius: 11px` on chip and `1px` on swatch are off-scale. Padding `0 9px 0 7px` is off-grid. Swatch box-shadow uses literal `rgba(0,0,0,0.4)` — could be tokenized but low value.

**Verdict:** `refine`. **Recommendation:** Chip radius → `radius.control` (2px); swatch radius → `radius.sharp` (0). Padding 9/7 → 8/8. Width swatch 8×8 stays — it's a token-worthy literal: `chip.swatch-size` if reused.

### 2.2 Run row ([RunRow.svelte](../../web/src/lib/components/sidebar/RunRow.svelte) + [app.css:269-308](../../web/src/app.css))

- Purpose: one row in the recent-runs list.
- Tokens: uses status tokens via inline `var(--status-*)` for the icon color.
- Density: 24px height, grid, gap-4 col / gap-2 row. ✓
- Type: 11.5px label, 11px verdict/metric, 10.5px age, 10px dot.
- Color: status-driven verdict color, accent rail when active. ✓
- State: hover / active. No focus style declared; relies on browser default.
- Motion: 80ms background swap.
- Duplication: distinct from `dash-ins .act` (24px ghost row) but conceptually similar.

**Findings:** Type drift (11.5/10.5/10), font-family declared as `-apple-system, "Inter"…` (drift from the page-default `system-ui, -apple-system`). Icon size hardcoded inline `width:12px; height:12px` per icon ([RunRow.svelte:68](../../web/src/lib/components/sidebar/RunRow.svelte)).

**Verdict:** `refine`. **Recommendation:** Use `font.sans` token; consolidate sizes to `text.sm`/`text.xs`; add focus-visible style.

### 2.3 Launch button ([LaunchButton.svelte](../../web/src/lib/components/sidebar/LaunchButton.svelte))

**Verdict:** `keep` pending deeper review. Recommendation: ensure it inherits the new button styling once §1.1 is done.

### 2.4 Workspace switcher ([app.css:500-620](../../web/src/app.css))

- Purpose: pick / create / delete workspace from top bar.
- Tokens: uses surface / border / text tokens consistently.
- Density: 24px row items, 20px disclosure name. ✓
- Type: 12px mono throughout.
- Color: status-error for delete; otherwise monochrome.
- State: rest / hover / selected / armed (delete) / disabled — full model.
- Motion: 80ms; `dash-ws-del` opacity transition is slick.
- Duplication: uses its own retry button instead of `Button` component.

**Findings:** `border-radius: 3px` on retry button (off-scale). `min-width: 160px` on menu (off-grid). Failure-state tri-state UI is clean and worth preserving.

**Verdict:** `refine`. **Recommendation:** Retry button → `Button variant="secondary" size="sm"` once §1.1 lands. Tokenize the `160px` if it recurs; leave alone if not.

### 2.5 Cube net ([CubeNet.svelte](../../web/src/lib/components/cube/CubeNet.svelte))

- Purpose: render a 6-face Rubik's cube state as an SVG net.
- Tokens: none. Hard-coded.
- Density: SVG-space — irrelevant to layout grid.
- Type: none.
- Color: `FACE_COLORS` literal; `STROKE = "#222"` literal.
- State: stickers transition fill 250ms.
- Motion: 250ms is appropriate (`motion.sticker`). ✓
- Duplication: **`FACE_COLORS` exists here and in [TimeStrip.svelte:76](../../web/src/lib/components/timestrip/TimeStrip.svelte) and Python `viz.py`.**

**Verdict:** `refine`. **Recommendation:** CSS vars for face fills (`face.U…face.B`, `face.stroke`); SVG `<rect fill="var(--face-U)" />` reads from tokens. Python sibling stays the source of truth for hex values; comment in `CubeNet.svelte` documents the mirror.

### 2.6 Cube panel chrome (viewport bar, axis gizmo, status text) ([CubePanel.svelte](../../web/src/lib/components/cube/CubePanel.svelte))

- Purpose: workbench frame around the cube net.
- Tokens: surface, border, accent — used. Status palette inline.
- Density: 24px viewport bar, 42px gizmo, 8px status corner. ✓
- Type: 11px mono labels (lowercase), 9px gizmo letters.
- Color: spine accent, status word colored from inline palette object.
- State: ghost mode dims the net to 30% opacity. ✓
- Motion: only the `<CubeNet>` transitions (sticker fill).
- Duplication: status palette (lines 58-64) duplicates `--status-*` tokens.

**Verdict:** `refine`. **Recommendation:** Replace inline palette object with `var(--status-${endStatus})`. Tokenize gizmo size and corner offset. The visual composition (spine + viewport-bar + grid bg + gizmo + status word) is the strongest single screen in the dashboard — preserve it carefully.

### 2.7 Playhead ([Playhead.svelte](../../web/src/lib/components/timestrip/Playhead.svelte))

- Purpose: vertical line marking the current time, with a timestamp tag.
- Tokens: accent, surface-0 — used.
- Density: 2px line, 5px hit zone, 3px tag padding.
- Type: 10px mono.
- Color: accent line + accent text on `surface-0` background — readable.
- State: pointer-down captures, drag updates `currentT`.
- Motion: none — direct manipulation. ✓
- Duplication: not duplicated.

**Findings:** `top: -1px` for tag is paired with the strip's 1px `border-top` — fragile if border changes. `width: 5px` for hit is a hidden literal; could be `playhead.hit-w`.

**Verdict:** `keep`. **Recommendation:** Lightly tokenize the magic numbers but leave the visual exactly as is; this is one of the most carefully designed components in the dashboard.

### 2.8 State thumbnail ([TimeStrip.svelte:566-593](../../web/src/lib/components/timestrip/TimeStrip.svelte))

- Purpose: tiny CubeNet placed at the moment a state changed.
- Tokens: surface, border, accent.
- Density: 64×48 with 4px top/bottom inset.
- Type: none (graphical).
- Color: monochrome chrome, face colors via embedded `<CubeNet>`.
- State: hover lifts border to accent + bumps z-index — clean.
- Motion: 80ms border / background.
- Duplication: thumb width `64` mirrors `THUMB_WIDTH_PX` and `MIN_PX_PER_EVENT` JS constants.

**Findings:** `transform: translateX(-32px)` is `width / -2`; the relationship is invisible. The 64px also drives event spacing; that coupling is invisible.

**Verdict:** `refine`. **Recommendation:** Promote to `strip.thumb-w` and `strip.thumb-center` (calc); use one source of truth across CSS, JS, and the event-spacing math.

### 2.9 Face histogram ([TimeStrip.svelte:599-632](../../web/src/lib/components/timestrip/TimeStrip.svelte))

- Purpose: per-state column of 6 bars showing how many cells of each face are home.
- Tokens: face palette via inline `FACE_COLORS`.
- Density: 36px column, 64px wide (matches thumb), 1px bar gap, 2/4 padding.
- Type: none.
- Color: face hex with dim/bright opacity (`0.55` rest / `1` full).
- State: full = `correct === 9`.
- Motion: 80ms opacity.
- Duplication: `FACE_COLORS` literal duplication (see §2.5).

**Verdict:** `keep`. **Recommendation:** Keep the visual as-is — this is one of the dashboard's signature ideas (Tufte small-multiples of solve progress). Deduplicate the palette.

### 2.10 Tag input + run notes grid ([RunNotes.svelte](../../web/src/lib/components/inspector/RunNotes.svelte) + [app.css:622-697](../../web/src/app.css))

- Purpose: editable run notes (title, tags, body) inside the inspector.
- Tokens: surface, border, text — used.
- Density: 22px row min-height, 70/1fr grid, 2/8 gap.
- Type: 11px label / 12px value mono.
- Color: monochrome.
- State: `.bare` textarea uses transparent → surface-2 on hover/focus — elegant.
- Motion: 80ms.
- Duplication: this grid layout duplicates the `.dash-ins .grid` (RunInspector), with the same 70/1fr column ratio.

**Findings:** `padding: 3px 0` on `.value` is off-grid; `padding-top: 3px; padding-bottom: 3px` on textarea matches the value rhythm but is a fragile coupling. Tag input chrome is good.

**Verdict:** `refine`. **Recommendation:** Extract a shared `<InspectorGrid>` primitive that both `.dash-ins .grid` and `.dash-run-notes` use, with the 70/1fr template as a token. Snap 3 → 4.

---

## 3. Systems

### 3.1 Top bar ([TopBar.svelte](../../web/src/lib/components/topbar/TopBar.svelte) + [app.css:310-375](../../web/src/app.css))

- Purpose: workspace switcher, run label, connection status dot, follow-back affordance.
- Tokens: outer chrome uses Tailwind shadcn (`bg-card border-b`); inner workspace switcher uses `dash-*` tokens from app.css.
- Density: 33px (`chrome.topbar`), `gap-1.5 px-3 py-2` outer / `gap-8` inner. ✓
- Type: `text-sm` outer, mostly 12px mono inner.
- Color: gradient bg (linear-gradient `surface-0 → 8%`), single accent green/yellow/red for connection.
- State: hover on `back to run · esc` and on workspace name.
- Motion: 80ms.
- Duplication: **outer bar styled with Tailwind classes; inner switcher styled with `dash-*` from CSS file. Two systems on one component.**

**Findings:** `bg-card` shows `oklch(0.17 0 0)` which differs from `surface-0` and from the gradient declared in `.dash-topbar`. The two declarations actually conflict — Tailwind `bg-card` wins because the `.dash-topbar` rule isn't applied (the outer `<div>` doesn't get that class). The gradient at `dash-topbar` is dead code. The bar uses `text-[10px] uppercase tracking-wider` literal for the back-to-run button.

**Verdict:** `refine`. **Recommendation:** Pick one styling layer (recommend the `dash-topbar` class — the gradient is good and the consolidated CSS is easier to maintain than bracket-style Tailwind). Apply the class to the outer div; remove the conflicting Tailwind utilities. Promote `gap`, `padding`, and the `text-[10px]` to tokens.

### 3.2 Left sidebar ([Sidebar.svelte](../../web/src/lib/components/sidebar/Sidebar.svelte))

- Purpose: workspace runs list (bucketed) + library tabs + filter chips + launch button.
- Tokens: outer uses Tailwind shadcn (`bg-card border-r w-[280px]`); rows use `dash-runrow`; chips use `dash-filter-word`.
- Density: 280px wide; tab row `py-1.5`; bucket gap-2; row gap-0.5 (= 2px, on grid).
- Type: `text-xs` (12px) tabs; `text-[10px]` bucket labels; row labels 11.5px.
- Color: `border-primary` on active tab — uses shadcn `primary` (white in dark mode), at odds with our `accent` cyan.
- State: tab rest / active; row rest / hover / active.
- Motion: tab swap and translate-x for mobile drawer (200ms).
- Duplication: outer chrome dual system (Tailwind + CSS classes).

**Findings:** Tab uses `border-b-2 border-primary` which, in our `.dark` block, makes `primary` white — a strong horizontal line. We probably want `accent` instead for consistency with playhead / focused-row.

**Verdict:** `refine`. **Recommendation:**
- Pick a single styling surface for sidebar chrome (recommend extracting a `.dash-sidebar` class).
- Active tab should use `border.element` for the rest position and `accent` for the active position.
- Bucket label `text-[10px]` → `text.xs` (10px) with `tracking.label` (already has `tracking-wide` which is close).

### 3.3 Cube panel ([CubePanel.svelte](../../web/src/lib/components/cube/CubePanel.svelte))

- See domain entries §2.5 (net), §2.6 (chrome). Composition is exemplary.

**Verdict:** `refine` (token-level only — no composition changes).

### 3.4 Time strip ([TimeStrip.svelte](../../web/src/lib/components/timestrip/TimeStrip.svelte))

- Purpose: 6 horizontal tracks (model, tools, distance, markers, states, faces) + ruler + sticky-left labels + scrubber.
- Tokens: surface, border, accent, grid — used. Inline `FACE_COLORS`. Inline font-family drift.
- Density: rich, dense, on-grid (40px tile, 80px lhead, 56px state row, 36px hist row). ✓
- Type: 11px mono labels.
- Color: monochrome chrome + per-track per-event color via `--ev-*` and per-tool via `--tool-*` tokens (consumed by child `MomentTrack`/`SpanTrack`).
- State: rest / hover / active for thumbs; sticky-left columns brighten on scroll; states-row + faces-row are visually paired.
- Motion: scrubber instant, hover 80ms, sticker 250ms (delegated to CubeNet).
- Duplication: `FACE_COLORS` ([:76](../../web/src/lib/components/timestrip/TimeStrip.svelte)), `THUMB_WIDTH_PX` ([:50](../../web/src/lib/components/timestrip/TimeStrip.svelte)), `MIN_PX_PER_EVENT` ([:138](../../web/src/lib/components/timestrip/TimeStrip.svelte)), `BASE_PLAYBACK_MS` ([:251](../../web/src/lib/components/timestrip/TimeStrip.svelte)), `LHEAD = 80` ([:181](../../web/src/lib/components/timestrip/TimeStrip.svelte)) — 5 named constants, 0 tokens.

**Verdict:** `refine`. **Recommendation:** This is the densest, hardest-working surface. Promote every named constant to a `strip.*` token and reference from both CSS and JS. Replace the local font-family with `font.sans`. Replace `FACE_COLORS` with token reads. The visual idea is the gold standard for the project — preserve composition, only consolidate values.

### 3.5 Trace tree ([TraceTree.svelte](../../web/src/lib/components/eventstream/TraceTree.svelte))

- Purpose: hierarchical model-turn / tool-call event log.
- Tokens: uses surface/border/text/accent through Tailwind arbitrary-bracket syntax: `bg-[var(--surface-1)]`, `text-[var(--text-primary)]`, `text-[12.5px]`, `pl-[18px]`, `min-w-[7rem]`, `max-w-[11rem]`.
- Density: 24px (h-6) rows. ✓
- Type: 12.5px outer container default, 11.5px label/summary, 11px header.
- Color: severity dot (status-error/warn/live/ok), active rail (accent), selected row (`surface-3`).
- State: rest / hover / active (playhead-aligned) / selected (focus stack).
- Motion: 200ms scroll-into-view smooth.
- Duplication: row grid template `grid-cols-[2px_16px_8px_minmax(7rem,11rem)_minmax(0,1fr)]` is repeated literal across header/turn/footer/child paths.

**Findings:** This component is the **worst offender for dual-system styling**. Tailwind arbitrary-bracket values are essentially inline styles wearing a Tailwind costume — they don't compose, don't deduplicate, and don't support hover states cleanly.

**Verdict:** `replace` (styling only — structure is good). **Recommendation:** Move the visual concerns into a scoped `<style>` block (or a `.dash-trace-*` class set in app.css) that reads tokens. Specifically:
- `.dash-trace-row` with the grid template defined once
- `text.md` for body, `text.sm` for labels (drop the 12.5/11.5 magic)
- 18px child indentation → `space.loose` + `space.tight` or a token `trace.child-indent`
- Tokenize the severity-dot color map exactly like `--status-*` (no `severityColor()` JS helper)

### 3.6 Inspector ([Inspector.svelte](../../web/src/lib/components/inspector/Inspector.svelte) + variants)

- Purpose: contextual right-side rail for run / event / prompt / agent details.
- Tokens: `dash-inspector`, `dash-ins .grid` use surface/border/text well.
- Density: 24px header, 22px grid rows, 8px padding.
- Type: 11px mono labels, 12px values.
- Color: monochrome with accent spine on event focus.
- State: empty / run / event / prompt / agent (lazy-loaded for prompt and agent). ✓
- Motion: only spine accent on focus (instant).
- Duplication: empty-state copy ("Pick a run from the sidebar — selection drives this pane.") could be a token; lazy-load `.empty Loading…` is duplicated.

**Findings:** The inspector composition is the cleanest in the app — same column rhythm as RunNotes, same surface, consistent state.

**Verdict:** `refine`. **Recommendation:** Promote the 70/1fr grid + 2/8 gap to a shared `<InspectorGrid>` (see §2.10). Otherwise leave alone.

### 3.7 Dialogs (composition pattern across launcher / new-workspace / delete-workspace / new-prompt / agent-form / compare)

- Purpose: modal forms.
- Tokens: shadcn `bg-popover` + ring; each dialog adds its own form chrome.
- Density: `gap-4 p-4` from primitive.
- Type: `text-sm` from primitive.
- Color: ring-foreground/10.
- State: animation (zoom + fade, 100ms).
- Motion: snappy. ✓
- Duplication: each dialog re-implements its form layout.

**Verdict:** `refine`. **Recommendation:** Tokenize the primitive (see §1.5). Then audit each dialog separately in the implementation pass — they may benefit from a shared `<DialogForm>` primitive that pairs an `<InspectorGrid>` body with the standard footer.

### 3.8 Library list ([LibraryList.svelte](../../web/src/lib/components/library/LibraryList.svelte))

**Verdict:** *deferred* — not deeply read in this pass. Schedule for the implementation pass after atoms land. Expected verdict: `refine` (same shape as Sidebar's run buckets).

---

## 4. App composition

### 4.1 Three-region layout ([Shell.svelte](../../web/src/lib/components/shell/Shell.svelte))

- Composition: sidebar (280) | center column [cube (1fr) / time (auto) / trace (38%)] | inspector (340).
- Center column has a thoughtful empty-state ghost that **preserves the layout** instead of collapsing to "sparse and weird" ([Shell.svelte:179-185](../../web/src/lib/components/shell/Shell.svelte)).
- Breakpoint: `<1024px` hides sidebar/inspector behind a hamburger; mobile drawer slides 280px from left.

**Verdict:** `keep`. **Recommendation:** None. The 38% reservation for the trace slot is well-justified and well-commented. The whole shape echoes the Resolve / AE / Blender three-pane workspace — exactly the charter intent.

### 4.2 Density toggle (charter §1, future)

- Currently dashboard is one density.
- Charter does not mandate a Detail-Level slider; Ableton's pattern is intriguing but not a current need.

**Verdict:** `refine` (deferred). **Recommendation:** Defer until we see a real density-conflict bug.

### 4.3 Keyboard parity

- Time strip: Space / Arrow / Shift-Arrow / Home / End. ✓
- Shell: Esc only.
- Workspace switcher: Esc closes menu.
- Cmd-K to open launcher: **not wired** (verified by reading [Shell.svelte:75-94](../../web/src/lib/components/shell/Shell.svelte) — only Esc).

**Verdict:** `refine`. **Recommendation:** Add Cmd-K (Ctrl-K on non-Mac) to Shell's keydown handler → `ui.launchDialogOpen = true`. Document the global keymap in `charter.md` or a sibling reference.

---

## Outside reading — design-critique

The plan called for a `/design-critique` essay-style read across the systems. Per the deliberation in the implementation phase, this should be invoked in a separate turn so the essay's full context is fresh and the response shape (long-form Jony-Ive-voiced) doesn't compress against this sweep's tighter format. The resulting essay belongs as an appendix to this file (a new `## Outside reading` section), or as its own sibling file `web/docs/design/critique.md` if it grows long.

**Status:** *pending — invoke `/design-critique` in a follow-up turn and append output here.* Reason for divergence from the plan: critique skill returns a single essay across the dashboard; per-system invocations would produce 7 essays where 1 is the better artifact, and the higher-fidelity essay benefits from being the only thing in its turn.

## Verification

- **Baseline screenshots:** *pending — dashboard not running.* When the user is ready, have the dev server up at `http://127.0.0.1:8000` and run `node web/scripts/probe.mjs --steps=web/docs/design/baseline-steps.json --base=http://127.0.0.1:8000`. (The steps file is the next thing to author; it doesn't exist yet.) The implementation pass will diff against these.
- **Internal consistency:** every "use canonical token X" recommendation in this file points at a token defined in [tokens.md](tokens.md). Checked.
- **Charter alignment:** every principle invoked in this file appears in [charter.md](charter.md). Checked.

## Next pass

The implementation plan will work the backlog summary above, top to bottom. Each item should land as a dedicated commit so the visual delta is reviewable in isolation.
