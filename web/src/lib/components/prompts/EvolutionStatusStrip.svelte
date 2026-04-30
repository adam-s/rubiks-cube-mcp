<script lang="ts">
	// Thin live strip that surfaces "a loop is running on this prompt".
	// Mounted above VersionList in PromptsView; only visible when the
	// active prompt has at least one running loop. Safety net is in the
	// TopBar (STOP ALL + SpendChip); this strip is the localized
	// "what's happening on THIS prompt right now" affordance.
	import { evolutionStore } from "$lib/assets/EvolutionStore";
	import { ui } from "$lib/stores/ui.svelte";
	import { humanizeApiError } from "$lib/api";
	import { logErr } from "$lib/debug";

	const matchingLoops = $derived.by(() => {
		const pid = ui.activePromptId;
		if (!pid) return [];
		return Array.from(ui.activeLoops.values()).filter(
			(lp) => lp.target_prompt_id === pid,
		);
	});

	let lastError = $state<string | null>(null);

	async function onCancel(workspace: string, loop_id: string) {
		lastError = null;
		try {
			await evolutionStore.cancel(workspace, loop_id);
		} catch (e) {
			lastError = humanizeApiError(e);
			logErr("EvolutionStatusStrip.cancel", "failed", e);
		}
	}
</script>

{#if matchingLoops.length > 0}
	<div class="ess" data-testid="evolution-status-strip">
		{#each matchingLoops as lp (lp.loop_id)}
			<div class="ess-row">
				<span class="ess-dot" aria-hidden="true"></span>
				<span class="ess-label">loop</span>
				<span class="ess-bit">
					iter {lp.iteration < 0 ? "—" : lp.iteration}/{lp.iteration_budget}
				</span>
				<span class="ess-bit">
					${lp.cost_used_usd.toFixed(4)} / ${lp.cost_budget_usd.toFixed(4)}
				</span>
				{#if lp.last_score !== null}
					<span class="ess-bit">score {lp.last_score.toFixed(3)}</span>
				{/if}
				<button
					type="button"
					class="ess-stop"
					onclick={() => onCancel(lp.workspace, lp.loop_id)}
					data-testid="ess-stop-{lp.loop_id}"
					title="Stop this loop"
				>stop</button>
			</div>
		{/each}
		{#if lastError}
			<p class="ess-err">{lastError}</p>
		{/if}
	</div>
{/if}

<style>
	.ess {
		border-bottom: 1px solid var(--border-soft);
		padding: 4px 8px;
		font-family: "JetBrains Mono", ui-monospace, monospace;
		font-size: 10px;
		color: var(--text-secondary);
		background: var(--surface-2);
	}
	.ess-row {
		display: flex;
		align-items: center;
		gap: 8px;
		min-height: 18px;
	}
	.ess-dot {
		display: inline-block;
		width: 6px;
		height: 6px;
		border-radius: 999px;
		background: var(--accent, #d49a2a);
		animation: ess-pulse 1.4s ease-in-out infinite;
	}
	.ess-label {
		text-transform: uppercase;
		letter-spacing: 0.04em;
		color: var(--text-muted);
	}
	.ess-bit { color: var(--text-secondary); }
	.ess-stop {
		margin-left: auto;
		padding: 0 6px;
		height: 16px;
		font-family: inherit;
		font-size: 9.5px;
		text-transform: lowercase;
		color: var(--status-error, #c0392b);
		background: transparent;
		border: 1px solid var(--status-error, #c0392b);
		border-radius: 3px;
		cursor: pointer;
	}
	.ess-stop:hover {
		background: var(--status-error, #c0392b);
		color: var(--text-on-strong, #fff);
	}
	.ess-err {
		margin-top: 4px;
		color: var(--status-error);
	}
	@keyframes ess-pulse {
		0%, 100% { opacity: 0.55; }
		50%      { opacity: 1; }
	}
</style>
