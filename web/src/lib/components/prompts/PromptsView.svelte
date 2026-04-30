<script lang="ts">
	// Hub view that splits the prompts surface into two sub-views by
	// kind. Coach and Target prompts share the SAME storage entity
	// (Prompt) but their statistics, verbs, and companion columns
	// differ enough that mixing them in one list was leaky. The split
	// is at the presentation layer only — backend storage is unchanged.
	//
	// Right three columns (versions / coach-of-this-target / detail)
	// are shared across tabs; only the left list and the col-coach
	// mounting differ:
	//   • target tab → TargetPromptsList + CoachColumn (which coach
	//     loops have run on this target)
	//   • coach   tab → CoachPromptsList; CoachColumn is hidden
	//     (coach prompts don't have a coach themselves).
	import type {
		CoachPromptListItem,
		Prompt,
		RecentRun,
		TargetPromptListItem,
	} from "$lib/api";
	import { humanizeApiError } from "$lib/api";
	import { promptStore } from "$lib/assets/PromptStore";
	import { runStore } from "$lib/assets/RunStore";
	import { ui } from "$lib/stores/ui.svelte";
	import { TabStrip, type Tab } from "$lib/components/ui/tab-strip";
	import { SubHeaderBar } from "$lib/components/ui/sub-header-bar";
	import PromptSearchBar from "./PromptSearchBar.svelte";
	import VersionList from "./VersionList.svelte";
	import VersionDetail from "./VersionDetail.svelte";
	import EvolutionStatusStrip from "./EvolutionStatusStrip.svelte";
	import EvolveDialog from "./EvolveDialog.svelte";
	import CoachColumn from "./CoachColumn.svelte";
	import TargetPromptsList from "./target/TargetPromptsList.svelte";
	import CoachPromptsList from "./coach/CoachPromptsList.svelte";
	import { logErr } from "$lib/debug";

	let targetPrompts = $state<TargetPromptListItem[]>([]);
	let coachPrompts = $state<CoachPromptListItem[]>([]);
	let recentRuns = $state<RecentRun[]>([]);
	let loadError = $state<string | null>(null);

	let prompt = $state<Prompt | null>(null);
	let promptError = $state<string | null>(null);
	let openEditor = $state(false);

	const tab = $derived(ui.promptsHubTab);
	const isTargetTab = $derived(tab === "target");

	const tabs: Tab[] = $derived([
		{
			id: "target",
			label: "prompts",
			count: targetPrompts.length,
			testid: "prompts-hub-tab-target",
		},
		{
			id: "coach",
			label: "coaches",
			count: coachPrompts.length,
			testid: "prompts-hub-tab-coach",
		},
	]);

	function newTarget() {
		// Target prompts go through the wizard so the user can pair
		// them with an agent + budget in one shot. This is the
		// dominant authoring flow.
		ui.openWizard({ promptId: null, agentId: null, startAt: "prompt" });
	}

	async function newCoach() {
		// Coach prompts mint inline with the default coaching template
		// pre-filled, then open in-place for editing. The flow is
		// fundamentally different from target authoring — coaches are
		// rare, meta-level, and the right starting point is "edit the
		// default" not "describe a new task."
		const ws = ui.selectedWorkspaceId;
		if (!ws) return;
		try {
			const created = await promptStore.mintCoach({
				workspace: ws,
				create: { name: "Coach prompt" },
			});
			ui.activePromptId = created.id;
			ui.focused = { kind: "prompt", id: created.id };
			ui.bumpReload();
		} catch (e) {
			logErr("PromptsView.newCoach", "failed", e);
			loadError = humanizeApiError(e);
		}
	}

	$effect(() => {
		const ws = ui.selectedWorkspaceId;
		void ui.reloadVersion;
		// Both views are kept mounted (Shell uses class:hidden); fetch
		// only when the prompts view is actually visible.
		if (ui.viewMode !== "prompts") return;
		if (!ws) {
			targetPrompts = [];
			coachPrompts = [];
			recentRuns = [];
			return;
		}
		let cancelled = false;
		loadError = null;
		// Fetch both kinds + recent runs in parallel. Keeping the tab
		// counts (in the TabStrip header) live regardless of which tab
		// is active matters when a user mints a coach prompt while
		// viewing targets — the coach tab's count bumps without a
		// refetch on tab switch.
		promptStore.listTargets({ workspace: ws })
			.then((p) => { if (!cancelled) targetPrompts = p; })
			.catch((e) => { if (!cancelled) loadError = `targets: ${(e as Error).message}`; });
		promptStore.listCoaches({ workspace: ws })
			.then((p) => { if (!cancelled) coachPrompts = p; })
			.catch((e) => { if (!cancelled) loadError = `coaches: ${(e as Error).message}`; });
		runStore.recent(ws, 200)
			.then((rr) => { if (!cancelled) recentRuns = rr; })
			.catch((e) => { if (!cancelled) loadError = `runs: ${(e as Error).message}`; });
		return () => { cancelled = true; };
	});

	const fallbackPromptId = $derived.by<string | null>(() => {
		const rid = ui.selectedRunId;
		if (!rid) return null;
		const r = recentRuns.find((x) => x.run_id === rid);
		const m = r?.meta;
		return typeof m?.prompt_id === "string" ? m.prompt_id : null;
	});
	const effectivePromptId = $derived(ui.activePromptId ?? fallbackPromptId);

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
	<div class="pv-tabs">
		<TabStrip
			{tabs}
			activeId={tab}
			onSelect={(id) => (ui.promptsHubTab = id as "target" | "coach")}
			flex="auto"
			ariaLabel="Prompts kind"
			testid="prompts-hub-tabs"
		/>
	</div>
	<div class="pv-body">
		<div class="pv-col col-prompts">
			<span class="spine" aria-hidden="true"></span>
			{#if isTargetTab}
				<PromptSearchBar
					count={targetPrompts.length}
					actionLabel="+ new prompt"
					onAction={newTarget}
				/>
			{:else}
				<PromptSearchBar
					count={coachPrompts.length}
					actionLabel="+ new coach"
					onAction={newCoach}
				/>
			{/if}
			<!-- Empty subheader strip — placeholder that preserves the
			     canonical column-top rhythm (28px header + 28px subheader
			     = 56px total, see .claude/reference/design-language.md).
			     col-versions has SubHeaderBar with "+ Evolve", col-coach
			     has its own subheader, col-detail has TabStrip. Without
			     this empty peer, col-prompts' content sits 28px higher
			     than its neighbours and the row of column-tops reads as
			     a broken strip. Future filter/sort chips would land here. -->
			<SubHeaderBar testid="prompts-list-subheader" />
			{#if isTargetTab}
				<TargetPromptsList prompts={targetPrompts} activeId={effectivePromptId} />
			{:else}
				<CoachPromptsList prompts={coachPrompts} activeId={effectivePromptId} />
			{/if}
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
		{#if isTargetTab}
			<!-- CoachColumn shows which coach loops have run on the active
			     TARGET prompt. Coach prompts don't have a coach themselves
			     (they're not evolved by loops; they're authored manually),
			     so this column is hidden when on the coach tab. -->
			<div class="pv-col col-coach" data-testid="prompt-coach">
				<span class="spine" aria-hidden="true"></span>
				<CoachColumn {prompt} />
			</div>
		{/if}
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
	/* Top tab strip — same primitive used in VersionDetail. Demoted:
	   the page-level "prompts" tab in the global header carries
	   stronger weight than this kind-selector should, so we shrink
	   the TabStrip's visual rhythm here. The tabs only meaningfully
	   apply to col-1, so the strip sits visually as col-1's header
	   prelude rather than spanning the hub like a primary navigation. */
	.pv-tabs {
		flex: 0 0 auto;
		border-bottom: 1px solid var(--border-soft);
	}
	.pv-tabs :global(.ts) {
		height: 22px;
		font-size: 10px;
		background: var(--surface-1);
	}
	.pv-tabs :global(.ts-tab) {
		padding: 0 10px;
		color: var(--text-muted);
	}
	.pv-tabs :global(.ts-tab.active) {
		color: var(--text-secondary);
		font-weight: 500;
	}
	.pv-body {
		flex: 1 1 auto;
		min-height: 0;
		display: flex;
		overflow: hidden;
		overflow-x: auto;
	}
	/* Sibling columns at the same nesting level. Each owns its 24px
	   header strip + body, sharing the spine accent rail across the
	   top so the row reads as one continuous strip. */
	.pv-col {
		position: relative;
		display: flex;
		flex-direction: column;
		min-width: 0;
		min-height: 0;
		overflow: hidden;
		background: var(--surface-1);
	}
	/* Three list columns share a width so their headers, list rows, and
	   meta lines line up baseline-for-baseline across the hub. col-detail
	   gets whatever's left. */
	.col-prompts,
	.col-versions,
	.col-coach {
		flex: 0 0 280px;
		border-right: 1px solid var(--border-soft);
	}
	.col-detail {
		flex: 1 1 auto;
	}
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
		.col-prompts,
		.col-versions,
		.col-coach { flex: 0 0 24vw; }
		.col-detail { flex: 1 1 auto; }
	}
	@media (max-width: 639px) {
		.col-prompts,
		.col-versions,
		.col-coach { flex-basis: min(320px, 84vw); }
		.col-detail { flex: 0 0 min(520px, 92vw); }
	}
</style>
