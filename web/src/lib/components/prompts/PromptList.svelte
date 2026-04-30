<script lang="ts">
	import type { PromptListItem, RecentRun } from "$lib/api";
	import {
		rollupStats,
		versionStats,
		runsForPrompt,
		formatStatsParts,
	} from "$lib/derive/promptStats";
	import { ui } from "$lib/stores/ui.svelte";
	import { timeago } from "$lib/format";
	import { Pill } from "$lib/components/ui/pill";
	import { StatsLine } from "$lib/components/ui/stats-line";

	interface Props {
		prompts: PromptListItem[];
		recentRuns: RecentRun[];
		// The id to render as "active" in the list. Owner (PromptsView)
		// resolves this from `ui.activePromptId ?? fallbackPromptId`,
		// where the fallback is derived from the selected run's
		// meta.prompt_id — so a URL-hydrated session with `?run=…`
		// highlights the run's prompt before any explicit click.
		activeId: string | null;
		// When the parent has a role filter applied, pass it so the
		// empty state can explain "no prompts match this filter"
		// rather than falsely claiming "no prompts at all."
		roleFilter?: "all" | "target" | "coach";
	}
	let { prompts, recentRuns, activeId, roleFilter = "all" }: Props = $props();

	function statsFor(promptId: string) {
		return formatStatsParts(rollupStats(versionStats(runsForPrompt(recentRuns, promptId))));
	}

	function pick(id: string) {
		ui.activePromptId = id;
		// Mirror to focused so keyboard / inspector layers stay coherent;
		// also matches existing PromptList behaviour from before the refactor.
		ui.focused = { kind: "prompt", id };
	}
</script>

<!-- The list itself owns the column tracks. Every row participates via
     subgrid so cells of the same kind (runs, %, $cost, time) line up at
     the same x across every row. Auto-sized columns expand to fit the
     widest cell across the whole list — a one-off huge value (e.g.
     "$1234.5678") just makes its column wider; identity falls back to
     `minmax(0, max-content)` so it shrinks and ellipses first when the
     panel is too narrow, never disrupting the data columns. -->
<div class="pl" data-testid="prompt-list">
	{#if prompts.length === 0}
		{#if roleFilter === "coach"}
			<p class="empty" data-testid="prompt-list-empty-coach">
				No coach prompts yet. Coach prompts are linked from
				orchestrator agents — open EvolveDialog and click
				<span class="empty-hl">"+ customize coach prompt"</span> on the
				Coach pane to mint your first one.
			</p>
		{:else if roleFilter === "target"}
			<p class="empty" data-testid="prompt-list-empty-target">
				No target prompts yet. A prompt becomes a target when a
				solver agent links to it or a loop runs against it.
			</p>
		{:else}
			<p class="empty">No prompts yet. Click "+ New" to create one.</p>
		{/if}
	{:else}
		<ul class="grid">
			{#each prompts as p (p.id)}
				{@const stats = statsFor(p.id)}
				{@const active = activeId === p.id}
				<li
					class="row"
					class:active
					data-testid="prompt-list-row"
					data-prompt-id={p.id}
					data-active={active ? "true" : "false"}
				>
					<button
						type="button"
						class="row-body"
						onclick={() => pick(p.id)}
						aria-pressed={active}
					>
						<span class="rail" aria-hidden="true"></span>
						<span class="line-1">
							<span class="identity" data-testid="prompt-list-name-{p.id}">{p.name}</span>
							<Pill label={`v${p.version}`} />
							{#if p.roles?.includes("coach")}
								<span class="role-badge role-coach" data-testid="prompt-role-coach" title="Linked from an orchestrator agent">coach</span>
							{/if}
							{#if p.roles?.includes("target")}
								<span class="role-badge role-target" data-testid="prompt-role-target" title="Linked from a solver agent or used as a loop target">target</span>
							{/if}
						</span>
						<StatsLine {stats} />
						<span class="time">{timeago(p.created_ns)}</span>
					</button>
				</li>
			{/each}
		</ul>
	{/if}
</div>

<style>
	.pl {
		flex: 1 1 auto;
		display: flex;
		flex-direction: column;
		min-height: 0;
		overflow: hidden;
	}
	.empty {
		padding: 12px;
		color: var(--text-muted);
		font-size: 11px;
		line-height: 1.5;
	}
	.empty-hl {
		color: var(--accent);
		font-family: var(--font-mono);
		font-size: 10.5px;
	}
	/* Column tracks owned by the list. Order:
	     [rail]   2px       — accent rail at the left edge
	     [body]   1fr       — span used by line 1 (identity + chip)
	                          AND by the runs cell (line 2 col 1)
	     [pct]    auto      — the % cell (line 2 col 2), right-aligned
	     [cost]   auto      — the $cost cell (line 2 col 3), right-aligned
	     [stretch] 1fr      — fills remaining space so time pins right
	     [time]   auto      — relative-time, right-aligned

	   line-1 spans `body` → `time`, using its own internal flex layout
	   so identity and chip stay glued together. Line 2 cells live in
	   their own columns; column widths are set by the widest cell ACROSS
	   THE WHOLE LIST, which is exactly what makes them line up. */
	.grid {
		flex: 1 1 auto;
		overflow-y: auto;
		list-style: none;
		margin: 0;
		padding: 4px 0;
		display: grid;
		grid-template-columns:
			[rail] 2px
			[body] minmax(0, 1fr)
			[pct] auto
			[cost] auto
			[stretch] minmax(0, 1fr)
			[time] auto;
		grid-auto-rows: max-content;
		align-content: start;
		row-gap: 1px;
	}
	.row {
		display: grid;
		grid-template-columns: subgrid;
		grid-column: 1 / -1;
		align-items: stretch;
		transition: background 80ms ease-out;
	}
	.row:hover { background: var(--surface-2); }
	.row.active { background: var(--accent-soft); }

	.row-body {
		display: grid;
		grid-template-columns: subgrid;
		grid-column: 1 / -1;
		grid-template-rows: auto auto;
		row-gap: 3px;
		column-gap: 12px;
		align-items: center;
		padding: 6px 10px 6px 0;
		background: transparent;
		border: 0;
		text-align: left;
		cursor: pointer;
		color: var(--text-primary);
		font-family: var(--font-sans);
		font-size: 11.5px;
		font-variant-numeric: tabular-nums slashed-zero;
	}
	.row-body:focus-visible { outline: 1px solid var(--accent); outline-offset: -1px; }

	.rail {
		grid-column: rail;
		grid-row: 1 / span 2;
		width: 2px;
		align-self: stretch;
		background: transparent;
		border-radius: 0 1px 1px 0;
	}
	.row.active .rail { background: var(--accent); }

	/* Line 1 spans the body→time band and uses its own flex so identity
	   and chip stay glued together at the left, then the rest is just
	   trailing whitespace. */
	.line-1 {
		grid-column: body / -1;
		grid-row: 1;
		display: flex;
		align-items: center;
		gap: 8px;
		min-width: 0;
	}
	.identity {
		font-weight: 500;
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
		letter-spacing: 0.005em;
	}

	/* StatsLine emits three cells via display:contents — they land in
	   `body`, `pct`, `cost` columns respectively, all on grid row 2. */
	.row-body :global(.stats .cell.runs) {
		grid-column: body;
		grid-row: 2;
		text-align: left;
	}
	.row-body :global(.stats .cell.pct) {
		grid-column: pct;
		grid-row: 2;
		justify-self: end;
	}
	.row-body :global(.stats .cell.cost) {
		grid-column: cost;
		grid-row: 2;
		justify-self: end;
	}

	.time {
		grid-column: time;
		grid-row: 2;
		justify-self: end;
		color: var(--text-muted);
		font-family: var(--font-mono);
		font-size: 10px;
		letter-spacing: 0.02em;
		white-space: nowrap;
	}

	/* Role badges sit inline with the version pill. Same density and
	   typography as the head/auto pills used elsewhere; tone differs
	   so the row reads at a glance. coach=accent (the color of the
	   spine accent rail), target=secondary (less loud — most prompts
	   ARE targets, only some are coach prompts). */
	.role-badge {
		display: inline-flex;
		align-items: center;
		padding: 0 5px;
		height: 13px;
		font-family: var(--font-mono);
		font-size: 9px;
		text-transform: lowercase;
		letter-spacing: 0.04em;
		border-radius: 2px;
		border: 1px solid var(--border-soft);
		color: var(--text-muted);
		flex: 0 0 auto;
	}
	.role-badge.role-coach {
		color: var(--accent);
		border-color: var(--accent);
		opacity: var(--opacity-strong);
	}
	.role-badge.role-target {
		color: var(--text-secondary);
		border-color: var(--border-element);
	}
</style>
