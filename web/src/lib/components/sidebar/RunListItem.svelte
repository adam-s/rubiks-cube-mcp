<script lang="ts">
	import RunRow from "./RunRow.svelte";
	import { ui } from "$lib/stores/ui.svelte";
	import { loopRollup, type RunGroup } from "./groupRuns";

	interface Props {
		group: RunGroup;
	}
	let { group }: Props = $props();

	// Default-collapsed for loops — the higher-density default. The
	// user can expand to see solver iterations one click in. Per-group
	// expansion state is local to this component instance; flipping
	// across rerenders is rare enough that we don't need a store.
	let expanded = $state(false);

	const rollup = $derived(
		group.kind === "loop"
			? loopRollup(group.orchestrator, group.solvers)
			: null,
	);

	function isActive(runId: string): boolean {
		return ui.focused?.kind === "run" && ui.focused.id === runId;
	}
	function isLive(runId: string): boolean {
		return ui.activeRuns.has(runId);
	}
</script>

{#if group.kind === "solo"}
	<RunRow
		run={group.run}
		active={isActive(group.run.run_id)}
		live={isLive(group.run.run_id)}
	/>
{:else}
	<!-- Loop header row: orchestrator with the rollup totals, plus a
	     chevron toggle. Click on the chevron expands; click on the row
	     body focuses the orchestrator like any other run row. -->
	<RunRow
		run={group.orchestrator}
		active={isActive(group.orchestrator.run_id)}
		live={isLive(group.orchestrator.run_id)}
		tokensOverride={rollup ? { in: rollup.tokensIn, out: rollup.tokensOut } : null}
		costOverride={rollup ? rollup.cost : null}
		turnsOverride={rollup ? rollup.turns : null}
		expanded={expanded}
		onToggle={() => (expanded = !expanded)}
		rollup={true}
	/>
	{#if expanded}
		{#each group.solvers as solver (solver.run_id)}
			<RunRow
				run={solver}
				active={isActive(solver.run_id)}
				live={isLive(solver.run_id)}
				depth={1}
			/>
		{/each}
	{/if}
{/if}
