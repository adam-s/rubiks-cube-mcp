<script lang="ts">
	// Live cumulative spend across every active loop. Renders iff at
	// least one loop is running; tone escalates with budget consumption
	// so the user has peripheral-vision warning before the budget hits
	// (per observability principle 3.3).
	import { ui } from "$lib/stores/ui.svelte";

	const totals = $derived.by(() => {
		let used = 0;
		let budget = 0;
		for (const lp of ui.activeLoops.values()) {
			used += lp.cost_used_usd;
			budget += lp.cost_budget_usd;
		}
		const pct = budget > 0 ? (used / budget) * 100 : 0;
		return { used, budget, pct };
	});

	const tone = $derived.by(() => {
		const p = totals.pct;
		if (p >= 100) return "error";
		if (p >= 80) return "warn";
		if (p >= 50) return "secondary";
		return "muted";
	});

	function fmtUsd(v: number): string {
		// Many iterations cost <1¢; show 4 decimals so motion is visible.
		return `$${v.toFixed(4)}`;
	}
</script>

{#if ui.activeLoops.size > 0}
	<span
		class="spend"
		data-tone={tone}
		data-testid="spend-chip"
		title="Cumulative cost across active loops"
	>
		<span class="spend-amt">{fmtUsd(totals.used)}</span>
		<span class="spend-sep">/</span>
		<span class="spend-budget">{fmtUsd(totals.budget)}</span>
		<span class="spend-pct">({totals.pct.toFixed(1)}%)</span>
	</span>
{/if}

<style>
	.spend {
		display: inline-flex;
		align-items: baseline;
		gap: 4px;
		height: 22px;
		padding: 0 8px;
		border: 1px solid var(--border-soft);
		border-radius: 4px;
		font-family: "JetBrains Mono", ui-monospace, monospace;
		font-size: 10px;
		color: var(--text-muted);
		text-transform: lowercase;
		letter-spacing: 0.02em;
	}
	.spend[data-tone="secondary"] { color: var(--text-secondary); }
	.spend[data-tone="warn"] {
		color: var(--status-warn, #d49a2a);
		border-color: var(--status-warn, #d49a2a);
	}
	.spend[data-tone="error"] {
		color: var(--status-error, #c0392b);
		border-color: var(--status-error, #c0392b);
	}
	.spend-pct { opacity: 0.7; }
</style>
