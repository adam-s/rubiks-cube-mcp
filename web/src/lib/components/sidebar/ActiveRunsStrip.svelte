<script lang="ts">
	import { ui } from "$lib/stores/ui.svelte";
	import { runStore } from "$lib/assets/RunStore";
	import { evolutionStore } from "$lib/assets/EvolutionStore";
	import { X } from "lucide-svelte";

	const runs = $derived(Array.from(ui.activeRuns.values()));
	const loops = $derived(Array.from(ui.activeLoops.values()));

	async function onCancelRun(run_id: string) {
		try {
			await runStore.cancel(run_id);
		} catch {
			/* ignore */
		}
	}

	async function onCancelLoop(workspace: string, loop_id: string) {
		try {
			await evolutionStore.cancel(workspace, loop_id);
		} catch {
			/* ignore */
		}
	}

	function pickLoop(workspace: string, target_prompt_id: string) {
		ui.selectedWorkspaceId = workspace;
		ui.viewMode = "prompts";
		ui.focusPromptOfKind("target", target_prompt_id);
	}
</script>

{#if loops.length > 0 || runs.length > 0}
	<div class="border-b px-2 py-2" data-testid="active-runs-strip">
		{#if loops.length > 0}
			<div
				class="text-muted-foreground mb-1 text-[10px] uppercase tracking-wide"
			>
				loops ({loops.length})
			</div>
			<div class="mb-2 flex flex-col gap-1">
				{#each loops as lp (lp.loop_id)}
					<div class="flex items-center gap-1 text-xs">
						<span
							class="inline-block h-1.5 w-1.5 animate-pulse rounded-full bg-orange-400"
						></span>
						<button
							type="button"
							class="truncate font-mono text-[10px] hover:text-foreground"
							onclick={() => pickLoop(lp.workspace, lp.target_prompt_id)}
							title="Open this loop's target prompt"
						>iter {lp.iteration < 0 ? "—" : lp.iteration}/{lp.iteration_budget}
							· ${lp.cost_used_usd.toFixed(4)}</button>
						<button
							type="button"
							class="text-muted-foreground hover:text-destructive ml-auto"
							aria-label="Stop loop"
							onclick={() => onCancelLoop(lp.workspace, lp.loop_id)}
							data-testid="active-loop-stop-{lp.loop_id}"
						>
							<X class="h-3 w-3" />
						</button>
					</div>
				{/each}
			</div>
		{/if}
		{#if runs.length > 0}
			<div
				class="text-muted-foreground mb-1 text-[10px] uppercase tracking-wide"
			>
				active ({runs.length})
			</div>
			<div class="flex flex-col gap-1">
				{#each runs as a (a.run_id)}
					<div class="flex items-center gap-1 text-xs">
						<span
							class="inline-block h-1.5 w-1.5 animate-pulse rounded-full bg-green-500"
						></span>
						<span class="truncate font-mono text-[10px]">…{a.run_id.slice(-8)}</span>
						<button
							type="button"
							class="text-muted-foreground hover:text-destructive ml-auto"
							aria-label="Cancel run"
							onclick={() => onCancelRun(a.run_id)}
						>
							<X class="h-3 w-3" />
						</button>
					</div>
				{/each}
			</div>
		{/if}
	</div>
{/if}
