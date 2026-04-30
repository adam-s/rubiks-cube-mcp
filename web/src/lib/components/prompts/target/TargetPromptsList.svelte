<script lang="ts">
	// Target-prompts list. Each row shows the divergent stats column
	// for the target kind: runs / solved% / total cost — aggregates the
	// server computes per-prompt from the workspace's recent runs.
	// Click a row to focus the prompt in the right three columns.
	//
	// All per-row visuals (typography, padding, gaps, rail, hover/active,
	// stats tone) are owned by .dash-list / .dash-list-row in app.css —
	// every prompt-hub list reaches that same vocabulary so siblings line
	// up baseline-for-baseline. This component only owns the parent grid's
	// named columns (kind-specific stats: runs / pct / cost).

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
		if (usd < 0.01) return "<$0.01";
		return `$${usd.toFixed(2)}`;
	}
</script>

<div class="pl" data-testid="target-prompts-list">
	{#if prompts.length === 0}
		<p class="empty" data-testid="target-prompts-empty">
			No prompts yet. Click <span class="empty-hl">"+ new prompt"</span>
			to write one.
		</p>
	{:else}
		<ul class="dash-list">
			{#each prompts as p (p.id)}
				{@const active = activeId === p.id}
				<li
					class="dash-list-row"
					class:is-active={active}
					data-testid="prompt-list-row"
					data-prompt-id={p.id}
					data-active={active ? "true" : "false"}
				>
					<button
						type="button"
						class="dash-list-row-body"
						onclick={() => pick(p.id)}
						aria-pressed={active}
					>
						<span class="dash-list-rail" aria-hidden="true"></span>
						<span class="dash-list-line-1">
							<span class="dash-list-identity" data-testid="prompt-list-name-{p.id}">{p.name}</span>
							<Pill label={`v${p.version}`} />
						</span>
						<span class="dash-list-line-2">
							<span class="dash-list-cell">{p.n_runs} {p.n_runs === 1 ? "run" : "runs"}</span>
							<span class="dash-list-cell tone-secondary">{fmtPct(p.n_runs, p.n_solved)}</span>
							<span class="dash-list-cell">{fmtCost(p.total_cost_usd)}</span>
							<span class="dash-list-time">{timeago(p.created_ns)}</span>
						</span>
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
</style>
