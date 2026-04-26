# Style guide — dense, dark, tool-first

The dashboard targets the aesthetic of professional production tools — Blender, Houdini, After Effects, DaVinci Resolve. The user's primary task is *watching agents work*; the UI must disappear. Three constraints follow:

1. **Information density** — every pixel earns its keep. No decorative whitespace, no rounded chrome, no card shadows.
2. **Dark grayscale, semantic color** — the UI is mostly grays. Color appears only when it carries meaning (status, track identity, active-element highlight).
3. **Monospace numerals everywhere** — frames, timestamps, costs, distances, IDs all use tabular monospace so columns align without manual padding.

## Palette

We extend the existing shadcn-svelte token system. Add these CSS variables to the dark theme:

```css
/* Surface stratification — three tones, very close together */
--surface-0:  hsl(0 0% 10%);   /* deepest panes (canvas backgrounds) */
--surface-1:  hsl(0 0% 14%);   /* default panel body */
--surface-2:  hsl(0 0% 18%);   /* header strips, raised rows */
--surface-3:  hsl(0 0% 22%);   /* hover, focused row */

/* Borders — 1px, subtle, separation by tone not by brightness */
--border-soft:  hsl(0 0% 22%);
--border-hard:  hsl(0 0% 28%);

/* Foreground */
--text-primary:    hsl(0 0% 92%);
--text-secondary:  hsl(0 0% 70%);
--text-muted:      hsl(0 0% 50%);
--text-disabled:   hsl(0 0% 35%);

/* Accent — single saturated highlight color used very sparingly */
--accent:          hsl(205 90% 60%);  /* selection, focused row outline, playhead */
--accent-soft:     hsl(205 90% 60% / 0.18);

/* Status — semantic, low-saturation */
--status-ok:       hsl(140 50% 50%);
--status-warn:     hsl(40 90% 60%);
--status-error:    hsl(355 70% 60%);
--status-live:     hsl(195 90% 55%);  /* the pulsing dot */
--status-cancel:   hsl(0 0% 55%);

/* Track / series colors for multi-line graphs (low saturation, distinguishable) */
--series-1:  hsl(0   55% 55%);   /* red */
--series-2:  hsl(40  60% 55%);   /* amber */
--series-3:  hsl(85  45% 55%);   /* yellow-green */
--series-4:  hsl(140 45% 55%);   /* green */
--series-5:  hsl(180 45% 55%);   /* teal */
--series-6:  hsl(220 50% 60%);   /* blue */
--series-7:  hsl(280 40% 60%);   /* purple */
--series-8:  hsl(330 45% 60%);   /* magenta */

/* Grid — for timelines, graph editors, dopesheets */
--grid-major:  hsl(0 0% 24%);
--grid-minor:  hsl(0 0% 18%);
--grid-bg:     hsl(0 0% 12%);
```

## Density

| Property | Value |
| --- | --- |
| Default font size | 12.5 px (`text-xs` is overused; introduce `text-2xs` = 11px and `text-2-5xs` = 12px) |
| Row height (lists, sidebar) | 24 px |
| Header strip height | 24 px |
| Padding (panel body) | 6 px |
| Padding (row inner) | 4 px 8 px |
| Gap (vertical lists) | 1 px |
| Border radius | 2 px max — the only rounded thing is buttons; lists, headers, scrubbers are square |

Compare with current shadcn defaults: most rows are 36–40 px. Halve everything. The result reads "tool", not "marketing site".

## Typography

- **UI font**: system sans (`-apple-system, "Inter", sans-serif`), medium weight 500 for labels, 400 for body.
- **Monospace**: `"JetBrains Mono", ui-monospace, monospace`. Always for: timestamps, frame numbers, token counts, costs, IDs, facelets, distances.
- **Numerals**: all numeric values use `font-variant-numeric: tabular-nums slashed-zero`. No proportional digits anywhere except prose.
- **Letter spacing**: `0.02em` on UPPERCASE section labels (`TODAY`, `YESTERDAY`); zero elsewhere.

## Header strips

Every panel has a 24px header strip in `--surface-2`. Layout: tab/title icon + label on the left; mode toggles + actions on the right. Examples in the Blender screenshots: `Tracking | Dopesheet | View | Name | Invert` — that's the model. No panel chrome below the strip; just `--border-soft` on the bottom.

```svelte
<header class="h-6 flex items-center justify-between px-1.5
               bg-[var(--surface-2)] border-b border-[var(--border-soft)]
               text-2xs text-[var(--text-secondary)]">
  <div class="flex items-center gap-1">
    <Icon class="size-3.5" />
    <select-menu>Tracking</select-menu>
    <select-menu>Dopesheet</select-menu>
    <select-menu>View</select-menu>
  </div>
  <div class="flex items-center gap-1">
    {actions}
  </div>
</header>
```

Tabs and menus *inside* a header are inline pulldowns, not buttons-with-chrome. They look like text until hovered.

## Lists (sidebar, library, recent runs)

- Row height 24 px. Hover background `--surface-3`. Selected row: `--surface-3` + 2px left border in `--accent`.
- Status icon → label → metadata, separated by single-space gap and middle-dot characters. No icons-with-circles, just glyph.
- Text overflow: ellipsis on the label column, never wrap.
- Time-bucket dividers (`TODAY`, `YESTERDAY`) are 16px tall, all-caps, `--text-muted`, no background.

## Buttons

- **Primary action button** (`+ New run`, `▶ Launch run`): 24px tall, `--surface-2` background, `--text-primary`, 1px `--border-hard` border, hover → `--surface-3`. No fill color until pressed (then `--accent-soft`).
- **Icon-only button**: 20×20, square, no border. Tooltip on hover.
- **Destructive** (Cancel run): same as primary but text in `--status-error`.
- **Disabled**: opacity 0.4 on text only; no separate disabled bg.

No glow, no shadow, no rounded "pill" shapes. Buttons are tiles.

## Inputs

- Number/text input: 22px tall, monospace, right-aligned for numerals, `--surface-0` background (recessed), 1px `--border-soft`. Focused: 1px `--accent` border, no glow.
- Select: same height, caret on right.
- Textarea (prompt body): monospace 12.5px, line-height 1.5, fixed-pitch.

## Status indicators

- **Live dot**: 6px circle, `--status-live`, `animation: pulse 2s ease-in-out infinite`.
- **Status icon column**: monochrome glyph, sized 12px. Color comes from semantic vars only.
- **Connection dot** (TopBar): solid green / amber / red dot, 6px, no chrome.

## Timeline surface — After Effects dopesheet model

This is the most important surface for "watching". Our events are discrete (spans + moments), so the **dopesheet pattern** (one track per metric/kind, playhead crosses all) fits better than a continuous graph editor. Graph mode is a toggle, not the default.

### Anatomy

```text
┌─ TopStrip (24px) ──────────────────────────────────────────────────────┐
│ T+04.821s   ◀◀ ◀ ▶ ▶▶   1×   ◢ event 14/47   [Graph│Dopesheet]         │
├─ TimeRuler (18px) ─────────────────────────────────────────────────────┤
│  0s    1s    2s    3s    4s ┃    5s    6s    7s   8s   9s   10s        │
├─ Tracks (24px each, gridded) ──────────────────────────────────────────┤
│ ►model      ●     ●     ●  ●┃●     ●     ●          (turn dots)        │
│ ►tools     ▭▭   ▭▭▭   ▭   ▭┃ ▭▭▭   ▭▭                                  │
│ ►distance  ╲___╱╲__   ╲___ ┃╲___╲                  (mini line)         │
│ ►cost           ╱─────────┃─────                                       │
└────────────────────────────────────────────────────────────────────────┘
```

### Top strip (24 px)

- Left: **timecode display** in monospace, the dominant readout. Two formats: `T+04.821s` (wallclock from run_start) and `event 14/47` (index). User can toggle; default is the wallclock.
- **Transport buttons**: `⏮ ⏪ ⏯ ⏩ ⏭` — first event, previous event, play/pause auto-scrub, next event, last event. 20×20 icon buttons, no fill.
- **Speed picker**: `0.25× · 0.5× · 1× · 2× · 4×` for auto-scrub.
- Right: **mode toggle**: `[Dopesheet | Graph]` — small inline tab, dopesheet default.

### Time ruler (18 px)

- Background `--grid-bg`. Major ticks every 1 s (or 10 events when index-paged), labels in `--text-muted` monospace 11 px, sitting on the bottom edge of the ruler with no background — the AE way.
- Minor ticks every 0.1 s / 1 event in `--grid-minor`.
- The current time is shown by the playhead, NOT a boxed label on the ruler. Keep it clean.

### Tracks (24 px each)

Each track is a horizontal lane keyed by event kind or metric. Track header (left, 80 px wide, `--surface-2`) shows a small expand glyph + the track name. Body (right, fills) is the actual lane:

- **Moment tracks** (e.g. `model_response`): events render as 6 px dots colored by status (green = ok, amber = warn, red = error). Stack horizontally; cluster when they overlap.
- **Span tracks** (e.g. `tool_call`): events render as bars from `started_ns` to `ended_ns` in a `--series-*` color keyed by tool name. AE-style — like a layer's "in to out" bar. Hovering shows a tooltip with args.
- **Continuous tracks** (`distance`, `cost`): a 1px line of the metric over time. Filled to baseline at 8% opacity for legibility. This is where the graph editor mini-view lives — same component, different render mode.
- **Marker track** (run_start, run_end, errors): full-height vertical line markers in `--status-*` colors, 1 px. No bg, just the line.

### Playhead

- 1 px vertical line in `--accent`, drawn through all tracks (top strip → tracks bottom).
- 4 px wide invisible hit area for dragging.
- A small monospace label at the *top* of the playhead — only the value, no chrome — giving the precise time / event index. AE puts the time readout in the corner, *not* on the playhead, but a tiny tag here helps when zoomed in.
- During auto-scrub, the playhead glides; when paused, it snaps to the nearest event.

### Workspace range / "in-out"

When focused on a sub-range (e.g. only this turn's tool_calls), AE shows a colored band on the ruler. We mirror this:

- A 4 px band along the bottom edge of the ruler in `--accent-soft`.
- Drag handles at both ends (4 px squares).
- Resets to the full range on double-click.

### Graph mode (secondary)

When toggled to Graph: the track lanes collapse into one taller pane and the continuous-track lines render at full height, overlaid, each in its `--series-*` color. Dopesheet bars/dots vanish. Same playhead, same scales.

### Sync contract

- All time-locked panes (CubeNet, Filmstrip, TraceTree highlight, Inspector if focused on an event) read `ui.currentT`.
- Click on the ruler or any track → set `ui.currentT`.
- Drag the playhead → continuous updates to `ui.currentT`.
- Auto-scrub → 60 fps RAF tick incrementing `ui.currentT` until the end, then stops.
- Keyboard: `Space` toggles play/pause, `←/→` step one event, `Shift+←/→` step 10, `Home/End` jump to first/last.

## Iconography

Use `lucide-svelte` (already vendored). Stroke width 1.5. Size 14×14 at default body, 12×12 inside dense rows. No filled shapes for icons — Blender uses thin strokes throughout.

## Motion

- Hover transitions: 80 ms ease-out on background only. Never on size, never on borders.
- Live pulse: 2 s ease-in-out, `opacity 0.6 → 1 → 0.6`.
- Playhead drag: zero animation; pixel-locked to pointer.
- Dialog open/close: fade only, 120 ms. No scale/slide.

## Things to avoid (regressions from the old look)

- Drop shadows on cards.
- Border radius > 2 px.
- Color-saturated backgrounds (filled blue selection, green success cards). Use thin colored borders or tiny dots instead.
- Mixed icon styles. Stay in one family (lucide).
- Proportional digits in any numeric column.
- Vertical padding > 4 px in list rows.
- "Marketing-style" hero spacing.

## Mapping back to the wireframes

| Surface (in wireframes) | Style cue |
| --- | --- |
| Three-column shell | `--surface-1` panes separated by 1px `--border-soft` dividers; no gaps between columns |
| TopBar | 24px header strip in `--surface-2`, breadcrumb in monospace, conn dot far right |
| Sidebar header (`+ New run`, `Active (n)`) | header strip in `--surface-2` |
| Run row | 24px tall, status glyph + label + metadata, monospace numerals, hover `--surface-3` |
| Filter chips | 18px tall, `--surface-0` background, 1px `--border-soft`; active chip flips to `--surface-3` + `--accent` left bar |
| Filmstrip + scrubber | grid bg `--grid-bg`, frames as `--surface-2` tiles, current frame outlined `--accent` |
| Trace span tree | tree lines in `--border-soft`, expand glyph in `--text-muted`, model_response label in `--text-primary`, `tool_call` rows nested with `--text-secondary` |
| **Distance · time chart** | the graph-editor surface above — fine grid, single line in a `--series-*` color, playhead synced to `currentT`, monospace axis labels |
| Inspector | `--surface-1` body, `--surface-2` field labels, monospace values, no card chrome |
| Launcher dialog | shadcn Dialog re-skinned: `--surface-1` body, `--surface-2` header, no rounded corners > 2px, monospace number inputs |
