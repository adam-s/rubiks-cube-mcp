<script lang="ts">
	// Emits three grid-friendly cells (`runs`, `pct`, `cost`) for the
	// list rows that consume StatsParts. The wrapping <span class="stats">
	// is `display: contents` so the cells become direct grid items of
	// whatever parent grid hosts the row — that's what lets peer cells
	// across rows share x-positions via the parent's named columns.

	import type { StatsParts } from "$lib/derive/promptStats";

	interface Props {
		stats: StatsParts;
	}
	let { stats }: Props = $props();
</script>

<span class="stats" class:dim={stats.empty}>
	<span class="cell runs">{stats.runs}</span>
	<span class="cell pct" data-tone={stats.pctTone}>{stats.empty ? "" : stats.pct}</span>
	<span class="cell cost">{stats.empty ? "" : stats.cost}</span>
</span>

<style>
	.stats { display: contents; }
	.cell {
		color: var(--text-muted);
		font-family: var(--font-mono);
		font-size: 10px;
		letter-spacing: 0.02em;
		font-variant-numeric: tabular-nums slashed-zero;
		white-space: nowrap;
	}
	.stats.dim .cell.runs { font-style: italic; }
	.cell.pct { font-weight: 500; }
	.cell.pct[data-tone="all"]  { color: var(--status-ok); }
	.cell.pct[data-tone="some"] { color: var(--text-secondary); }
	.cell.pct[data-tone="zero"] { color: var(--text-muted); font-weight: 400; }
	.cell.cost { color: var(--text-muted); }
</style>
