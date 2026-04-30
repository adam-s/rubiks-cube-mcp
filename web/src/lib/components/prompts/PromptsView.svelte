<script lang="ts">
	import type { Prompt, PromptListItem, RecentRun } from "$lib/api";
	import { promptStore } from "$lib/assets/PromptStore";
	import { runStore } from "$lib/assets/RunStore";
	import { ui } from "$lib/stores/ui.svelte";
	import PromptList from "./PromptList.svelte";
	import PromptSearchBar from "./PromptSearchBar.svelte";
	import VersionList from "./VersionList.svelte";
	import VersionDetail from "./VersionDetail.svelte";
	import EvolutionStatusStrip from "./EvolutionStatusStrip.svelte";
	import EvolveDialog from "./EvolveDialog.svelte";
	import CoachColumn from "./CoachColumn.svelte";
	import { SubHeaderBar } from "$lib/components/ui/sub-header-bar";

	let prompts = $state<PromptListItem[]>([]);
	let recentRuns = $state<RecentRun[]>([]);
	let loadError = $state<string | null>(null);

	// Active prompt detail. Lifted out of the now-removed PromptDetail
	// wrapper so VersionList and VersionDetail can be direct siblings of
	// the prompt list — three columns at the same nesting level, mirroring
	// the timeline view's Sidebar | center-col | Inspector rhythm.
	let prompt = $state<Prompt | null>(null);
	let promptError = $state<string | null>(null);
	let openEditor = $state(false);

	function newPrompt() {
		ui.openWizard({ promptId: null, agentId: null, startAt: "prompt" });
	}

	// Role-filter chips. Derived from the live `prompts` list so the
	// counts always match what's about to render. Order: all, target,
	// coach — broadest to narrowest, so the user reads "everything,
	// then narrow."
	const roleChips = $derived<Array<{ id: "all" | "target" | "coach"; label: string; count: number }>>([
		{ id: "all", label: "all", count: prompts.length },
		{ id: "target", label: "target", count: prompts.filter((p) => p.roles?.includes("target")).length },
		{ id: "coach", label: "coach", count: prompts.filter((p) => p.roles?.includes("coach")).length },
	]);
	const filteredPrompts = $derived(
		ui.promptsRoleFilter === "all"
			? prompts
			: prompts.filter((p) => p.roles?.includes(ui.promptsRoleFilter)),
	);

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

	// Prompt detail fetch — was previously inside PromptDetail.svelte. Live
	// here so VersionList + VersionDetail can be siblings of PromptList.
	$effect(() => {
		const id = effectivePromptId;
		const ws = ui.selectedWorkspaceId ?? "default";
		void ui.reloadVersion;
		if (!id) {
			prompt = null;
			promptError = null;
			return;
		}
		let cancelled = false;
		promptError = null;
		promptStore.get(id, { workspace: ws })
			.then((p) => {
				if (cancelled) return;
				prompt = p;
				// Default the version pin to head when none is set, or
				// when the existing pin doesn't belong to this prompt.
				const cur = ui.activePromptVersionId;
				const validHere = cur && p.versions.some((v) => v.id === cur);
				if (!validHere) ui.activePromptVersionId = p.head_version_id;
			})
			.catch((e) => { if (!cancelled) promptError = (e as Error).message; });
		return () => { cancelled = true; };
	});
</script>

<div class="pv" data-testid="prompts-view">
	{#if loadError}
		<p class="err">{loadError}</p>
	{/if}
	<div class="pv-body">
		<div class="pv-col col-prompts">
			<span class="spine" aria-hidden="true"></span>
			<PromptSearchBar
				count={filteredPrompts.length}
				actionLabel="+ new prompt"
				onAction={newPrompt}
			/>
			<!-- Subheader: role filter chips. The dashboard's prompts
			     entity has no intrinsic role — "coach" / "target" are
			     derived server-side from agent linkage + loop targets
			     (see api.py:api_list_prompts). Chips are a visual lens
			     over the same list, not a structural split. -->
			<SubHeaderBar testid="prompt-list-subheader">
				<div class="role-filter" role="tablist" aria-label="Filter prompts by role">
					{#each roleChips as chip (chip.id)}
						<button
							type="button"
							role="tab"
							class="role-chip"
							class:active={ui.promptsRoleFilter === chip.id}
							aria-selected={ui.promptsRoleFilter === chip.id}
							onclick={() => (ui.promptsRoleFilter = chip.id)}
							data-testid={`prompt-role-filter-${chip.id}`}
						>{chip.label} <span class="role-chip-count">({chip.count})</span></button>
					{/each}
				</div>
			</SubHeaderBar>
			<PromptList
				prompts={filteredPrompts}
				{recentRuns}
				activeId={effectivePromptId}
				roleFilter={ui.promptsRoleFilter}
			/>
		</div>
		<div class="pv-col col-versions">
			<span class="spine" aria-hidden="true"></span>
			<EvolutionStatusStrip />
			<VersionList
				{prompt}
				{recentRuns}
				onNewVersion={() => (openEditor = true)}
			/>
		</div>
		<div class="pv-col col-coach" data-testid="prompt-coach">
			<span class="spine" aria-hidden="true"></span>
			<CoachColumn {prompt} />
		</div>
		<div class="pv-col col-detail" data-testid="prompt-detail">
			<span class="spine" aria-hidden="true"></span>
			{#if promptError}
				<p class="err">{promptError}</p>
			{:else}
				<VersionDetail
					{prompt}
					{recentRuns}
					bind:openEditor
				/>
			{/if}
		</div>
	</div>
	<EvolveDialog />
</div>

<style>
	.pv {
		display: flex;
		flex-direction: column;
		flex: 1 1 auto;
		min-height: 0;
		overflow: hidden;
		background: var(--surface-1);
	}
	.err { color: var(--status-error); padding: 8px 12px; font-size: 11px; }
	.pv-body {
		flex: 1 1 auto;
		min-height: 0;
		display: flex;
		overflow: hidden;
		overflow-x: auto;
	}
	/* Four sibling columns at the same nesting level. Each owns its 24px
	   header strip + body, sharing the same .spine accent rail across the
	   top so the row reads as one continuous strip — mirroring timeline's
	   Sidebar / center-col / Inspector rhythm. */
	.pv-col {
		position: relative;
		display: flex;
		flex-direction: column;
		min-width: 0;
		min-height: 0;
		overflow: hidden;
		background: var(--surface-1);
	}
	.col-prompts {
		flex: 0 0 280px;
		border-right: 1px solid var(--border-soft);
	}
	.col-versions {
		flex: 0 0 260px;
		border-right: 1px solid var(--border-soft);
	}
	/* The Coach column is intentionally narrow — just wide enough for
	   one quoted line of reasoning to read comfortably (~36ch). When
	   the prompt has no coach the column still mounts (preserving the
	   four-column rhythm) and renders its empty-state CTA. */
	.col-coach {
		flex: 0 0 320px;
		border-right: 1px solid var(--border-soft);
	}
	.col-detail {
		flex: 1 1 auto;
	}
	/* 1px accent rail at top of each column. Matches the cube panel's
	   .spine treatment so the prompts view's top edge reads as the same
	   accent strip the timeline view shows. */
	.spine {
		position: absolute;
		top: 0;
		left: 0;
		right: 0;
		height: 1px;
		background: var(--accent);
		opacity: var(--opacity-strong);
		z-index: 1;
		pointer-events: none;
	}
	@media (max-width: 1100px) and (min-width: 640px) {
		.col-prompts { flex: 0 0 26vw; }
		.col-versions { flex: 0 0 22vw; }
		.col-coach { flex: 0 0 26vw; }
		.col-detail { flex: 1 1 auto; }
	}
	@media (max-width: 639px) {
		.col-prompts { flex-basis: min(320px, 84vw); }
		.col-versions { flex-basis: min(300px, 80vw); }
		.col-coach { flex-basis: min(320px, 84vw); }
		.col-detail { flex: 0 0 min(520px, 92vw); }
	}

	/* Role-filter chips inside PromptList's SubHeaderBar. Same density
	   and density tone as the existing pill primitives so the chip row
	   reads as a peer of the list rows below, not chrome above. The
	   active chip lights up in accent — same idiom as TabStrip. */
	.role-filter {
		display: flex;
		gap: 4px;
		flex: 1 1 auto;
	}
	.role-chip {
		padding: 0 8px;
		height: 18px;
		font-family: var(--font-mono);
		font-size: 10.5px;
		text-transform: lowercase;
		letter-spacing: 0.04em;
		color: var(--text-muted);
		background: transparent;
		border: 1px solid var(--border-soft);
		border-radius: 3px;
		cursor: pointer;
		transition: color 80ms ease-out, border-color 80ms ease-out, background 80ms ease-out;
	}
	.role-chip:hover { color: var(--text-secondary); border-color: var(--border-element); }
	.role-chip.active {
		color: var(--text-primary);
		border-color: var(--accent);
		background: var(--accent-soft);
	}
	.role-chip-count { color: var(--text-disabled); }
	.role-chip.active .role-chip-count { color: var(--text-muted); }
</style>
