<script lang="ts">
	import RunRow from "./RunRow.svelte";
	import { ui } from "$lib/stores/ui.svelte";
	import { timeago } from "$lib/format";
	import { ChevronRight, ChevronDown, Repeat } from "lucide-svelte";
	import {
		loopRollup,
		loopTargetPromptId,
		loopMostRecentNs,
		type RunGroup,
	} from "./groupRuns";

	interface Props {
		group: RunGroup;
	}
	let { group }: Props = $props();

	// Default-collapsed for loops — higher-density default. The user
	// can expand to see every iteration's runs. Per-group expansion
	// state is local to this component instance.
	let expanded = $state(false);

	function isActive(runId: string): boolean {
		return ui.focused?.kind === "run" && ui.focused.id === runId;
	}
	function isLive(runId: string): boolean {
		return ui.activeRuns.has(runId);
	}

	// Loop-header derived state (only used when group.kind === "loop")
	const rollup = $derived(group.kind === "loop" ? loopRollup(group.runs) : null);
	const targetPromptId = $derived(
		group.kind === "loop" ? loopTargetPromptId(group.runs) : null,
	);
	const mostRecentNs = $derived(
		group.kind === "loop" ? loopMostRecentNs(group.runs) : null,
	);
	const workspace = $derived(
		group.kind === "loop" && group.runs.length > 0 ? group.runs[0].workspace : null,
	);
	const loopLabel = $derived(
		group.kind === "loop" ? `loop …${group.loop_id.slice(-8)}` : "",
	);

	// Token / cost formatters (mirror RunRow's idiom for consistency)
	function fmtTokens(n: number): string {
		if (n < 1000) return String(n);
		if (n < 10_000) return `${(n / 1000).toFixed(1)}k`;
		if (n < 1_000_000) return `${Math.round(n / 1000)}k`;
		return `${(n / 1_000_000).toFixed(1)}M`;
	}
	function fmtCost(n: number): string {
		if (n < 0.0001 && n > 0) return "<$0.0001";
		return `$${n.toFixed(4)}`;
	}

	function onLoopHeaderClick() {
		// Same dual-action contract as a regular orchestrator row:
		// toggle expansion AND navigate. For a loop header, "navigate"
		// means switch to the prompts view focused on the loop's target
		// prompt — the same affordance the ActiveRunsStrip's pickLoop
		// button uses, so the resting list and the live strip lead to
		// the same place.
		expanded = !expanded;
		if (workspace) ui.selectedWorkspaceId = workspace;
		if (targetPromptId) {
			ui.viewMode = "prompts";
			ui.focusPromptOfKind("target", targetPromptId);
		}
	}

	function onLoopHeaderKeydown(e: KeyboardEvent) {
		if (e.key === "Enter" || e.key === " ") {
			e.preventDefault();
			onLoopHeaderClick();
		}
	}
</script>

{#if group.kind === "solo"}
	<RunRow
		run={group.run}
		active={isActive(group.run.run_id)}
		live={isLive(group.run.run_id)}
	/>
{:else}
	<!--
	  Synthesized loop-header row. Not a RunRow — a loop is not a run,
	  it's a long-lived parent of N (orchestrator, solver) iteration
	  pairs. The header lives on the same `.dash-runrow` grid so its
	  cells line up with every leaf row underneath. Click on the row
	  toggles expansion AND navigates to the loop's target prompt
	  (matching the ActiveRunsStrip pickLoop affordance).
	-->
	<div
		role="button"
		tabindex="0"
		onclick={onLoopHeaderClick}
		onkeydown={onLoopHeaderKeydown}
		class="dash-runrow"
		data-rollup="true"
		data-testid="run-list-loop-header"
		data-loop-id={group.loop_id}
	>
		<span class="rail" aria-hidden="true"></span>
		<span class="icon" data-testid="run-row-toggle" aria-hidden="true">
			{#if expanded}
				<ChevronDown style="width: 10px; height: 10px; color: var(--text-secondary);" />
			{:else}
				<ChevronRight style="width: 10px; height: 10px; color: var(--text-secondary);" />
			{/if}
		</span>
		<span class="lbl">{loopLabel}</span>
		<!-- Re-use the loop-pill grid track so columns align with sibling rows. -->
		<span class="loop-pill" data-orch="true" title="Evolution loop">
			<Repeat style="width: 9px; height: 9px;" />
		</span>
		<!-- Verdict cell — show iteration count instead of a per-run status. -->
		<span class="verdict" data-verdict="loop">{rollup?.iterations ?? 0} iter</span>
		<span class="tokens" title="Total tokens across this loop">
			{rollup
				? rollup.tokensIn + rollup.tokensOut === 0
					? "—"
					: fmtTokens(rollup.tokensIn + rollup.tokensOut)
				: "—"}
		</span>
		<span class="cost" title="Total cost across this loop">
			{rollup ? fmtCost(rollup.cost) : "—"}
		</span>
		<span class="turns" title="Run count in this loop">
			{group.runs.length}
		</span>
		<span class="age">{mostRecentNs ? timeago(mostRecentNs) : ""}</span>
	</div>
	{#if expanded}
		{#each group.runs as r (r.run_id)}
			<RunRow
				run={r}
				active={isActive(r.run_id)}
				live={isLive(r.run_id)}
				depth={1}
			/>
		{/each}
	{/if}
{/if}

<style>
	/* Loop pill / repeat icon styling — same grid cell as RunRow's
	   loop-pill for column alignment. The icon-as-pill is a denser
	   variant of the "loop"/"orch" text pills RunRow renders, since
	   the parent row is loop-shaped by definition and the text would
	   be redundant. */
	.loop-pill {
		grid-column: pill;
		display: inline-flex;
		align-items: center;
		justify-content: center;
		padding: 0 4px;
		height: 13px;
		border-radius: 2px;
		color: var(--accent, var(--text-secondary));
		border: 1px solid var(--accent, var(--border));
		align-self: center;
	}
	.dash-runrow[data-rollup="true"] {
		cursor: pointer;
	}
	.dash-runrow .verdict[data-verdict="loop"] {
		color: var(--text-secondary);
	}
</style>
