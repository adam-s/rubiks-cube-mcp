<script lang="ts">
	// Target-prompts list. Each row shows the divergent stats column
	// for the target kind: runs / solved% / total cost — aggregates
	// the server computes per-prompt from the workspace's recent runs.
	// Click a row to focus the prompt in the right three columns.
	import type { TargetPromptListItem } from "$lib/api";
	import { ui } from "$lib/stores/ui.svelte";
	import { timeago } from "$lib/format";
	import { Pill } from "$lib/components/ui/pill";

	interface Props {
		prompts: TargetPromptListItem[];
		activeId: string | null;
	}
	let { prompts, activeId }: Props = $props();

	function pick(id: string) {
		ui.activePromptId = id;
		ui.focused = { kind: "prompt", id };
	}

	function fmtPct(n_runs: number, n_solved: number): string {
		if (n_runs === 0) return "—";
		return `${Math.round((n_solved / n_runs) * 100)}%`;
	}
	function fmtCost(usd: number): string {
		if (usd <= 0) return "—";
		return `$${usd.toFixed(4)}`;
	}
</script>

<div class="pl" data-testid="target-prompts-list">
	{#if prompts.length === 0}
		<p class="empty" data-testid="target-prompts-empty">
			No target prompts yet. Click <span class="empty-hl">"+ new target"</span>
			to write one — it'll be evolved by a coach loop or run by a solver agent.
		</p>
	{:else}
		<ul class="grid">
			{#each prompts as p (p.id)}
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
						</span>
						<span class="cell runs">{p.n_runs} {p.n_runs === 1 ? "run" : "runs"}</span>
						<span class="cell pct">{fmtPct(p.n_runs, p.n_solved)}</span>
						<span class="cell cost">{fmtCost(p.total_cost_usd)}</span>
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
	/* Same column tracks the legacy PromptList used — kept stable so
	   the visual rhythm doesn't shift when migrating from the mixed
	   view. The row uses subgrid so cells of the same kind line up
	   across the whole list. */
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
	}
	.row.active .rail { background: var(--accent); }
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
	}
	.cell {
		grid-row: 2;
		font-family: var(--font-mono);
		font-size: 10.5px;
		color: var(--text-muted);
	}
	.cell.runs { grid-column: body; text-align: left; }
	.cell.pct { grid-column: pct; justify-self: end; color: var(--text-secondary); }
	.cell.cost { grid-column: cost; justify-self: end; }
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
</style>
