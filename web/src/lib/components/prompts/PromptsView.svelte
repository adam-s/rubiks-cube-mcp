<script lang="ts">
	import type { PromptListItem, RecentRun } from "$lib/api";
	import { promptStore } from "$lib/assets/PromptStore";
	import { runStore } from "$lib/assets/RunStore";
	import { ui } from "$lib/stores/ui.svelte";
	import PromptList from "./PromptList.svelte";
	import PromptDetail from "./PromptDetail.svelte";

	let prompts = $state<PromptListItem[]>([]);
	let recentRuns = $state<RecentRun[]>([]);
	let loadError = $state<string | null>(null);

	$effect(() => {
		const ws = ui.selectedWorkspaceId;
		void ui.reloadVersion;
		// Both views are kept mounted (Shell uses class:hidden), so this
		// effect would normally fire even when the user is in timeline
		// view — wasting one /prompts + one /runs/recent?n=200 per
		// workspace switch. Gate on viewMode so the prompts view only
		// fetches when it's actually visible. The list state is restored
		// on next show via the ui.reloadVersion bump that any mutation
		// triggers anyway.
		if (ui.viewMode !== "prompts") return;
		if (!ws) {
			prompts = [];
			recentRuns = [];
			return;
		}
		let cancelled = false;
		loadError = null;
		promptStore.list({ workspace: ws })
			.then((p) => { if (!cancelled) prompts = p; })
			.catch((e) => { if (!cancelled) loadError = `prompts: ${(e as Error).message}`; });
		// Pull the same window PromptInspector uses (200) so a moderately
		// busy workspace's "runs that used X" list isn't truncated to the
		// recent-50 the sidebar shows.
		runStore.recent(ws, 200)
			.then((rr) => { if (!cancelled) recentRuns = rr; })
			.catch((e) => { if (!cancelled) loadError = `runs: ${(e as Error).message}`; });
		return () => { cancelled = true; };
	});

	// Active prompt resolution. Explicit user click → ui.activePromptId.
	// Fallback → the prompt of the currently-selected run, derived from
	// its recent-runs meta (which already carries prompt_id, stamped at
	// launch by control.py).
	const fallbackPromptId = $derived.by<string | null>(() => {
		const rid = ui.selectedRunId;
		if (!rid) return null;
		const r = recentRuns.find((x) => x.run_id === rid);
		const m = r?.meta;
		return typeof m?.prompt_id === "string" ? m.prompt_id : null;
	});

	const effectivePromptId = $derived(ui.activePromptId ?? fallbackPromptId);

	function newPromptFromScratch() {
		ui.openWizard({ promptId: null, agentId: null, startAt: "prompt" });
	}
</script>

<div class="pv" data-testid="prompts-view">
	<!-- Match the cube panel's `.viewport-bar` styling so toggling between
	     the timeline and prompts views doesn't shift the content y-axis.
	     Same height, font, padding, and surface — just different content. -->
	<div class="viewport-bar" aria-hidden="false">
		<span>{prompts.length} prompt{prompts.length === 1 ? "" : "s"}</span>
		<button
			type="button"
			class="bar-action"
			onclick={newPromptFromScratch}
			data-testid="prompts-view-new"
		>+ new prompt</button>
	</div>
	{#if loadError}
		<p class="err">{loadError}</p>
	{/if}
	<div class="pv-body">
		<PromptList {prompts} {recentRuns} activeId={effectivePromptId} />
		{#if effectivePromptId && ui.selectedWorkspaceId}
			<PromptDetail prompt_id={effectivePromptId} workspace={ui.selectedWorkspaceId} {recentRuns} />
		{:else}
			<div class="empty">
				<p>Pick a prompt on the left to see its versions and runs, or click "+ new prompt" to start one.</p>
			</div>
		{/if}
	</div>
</div>

<style>
	.pv {
		display: flex;
		flex-direction: column;
		flex: 1 1 auto;
		min-height: 0;
		overflow: hidden;
	}
	/* Mirrors `.viewport-bar` in CubePanel — same height + font + surface
	   so the cube/timeline view and the prompts view present the same
	   header chrome. Toggling between them must not shift the body. */
	.viewport-bar {
		flex: 0 0 auto;
		height: var(--chrome-viewport-bar);
		display: flex;
		align-items: center;
		justify-content: space-between;
		padding: 0 8px;
		background: var(--surface-2);
		border-bottom: 1px solid var(--border-soft);
		font-family: var(--font-mono);
		font-size: 11px;
		color: var(--text-secondary);
		text-transform: lowercase;
		letter-spacing: 0;
	}
	.bar-action {
		background: transparent;
		border: 0;
		padding: 0;
		color: var(--text-muted);
		font: inherit;
		cursor: pointer;
		text-decoration: none;
	}
	.bar-action:hover { color: var(--text-primary); }
	.bar-action:focus-visible { outline: 1px solid var(--accent); outline-offset: 2px; }
	.err { color: var(--status-error); padding: 8px 12px; font-size: 11px; }
	.pv-body {
		flex: 1 1 auto;
		min-height: 0;
		display: flex;
		overflow: hidden;
	}
	.empty {
		flex: 1 1 auto;
		display: flex;
		align-items: center;
		justify-content: center;
		color: var(--text-muted);
		font-size: 12px;
		padding: 24px;
	}
</style>
