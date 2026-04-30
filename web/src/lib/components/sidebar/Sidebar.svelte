<script lang="ts">
	import type { RecentRun } from "$lib/api";
	import { workspaceStore } from "$lib/assets/WorkspaceStore";
	import { ui } from "$lib/stores/ui.svelte";
	import type { WorkspaceSocket } from "$lib/realtime/socket.svelte";
	import ActiveRunsStrip from "./ActiveRunsStrip.svelte";
	import RunListItem from "./RunListItem.svelte";
	import { groupByLoop } from "./groupRuns";
	import WorkspaceTree from "$lib/components/library/WorkspaceTree.svelte";
	import { TabStrip } from "$lib/components/ui/tab-strip";

	// Shell owns the WorkspaceSocket lifetime so prompts-view also benefits
	// from `prompt_changed` / `agent_changed` / `run_changed` broadcasts.
	// Sidebar just consumes it.
	let { workspaceSocket }: { workspaceSocket: WorkspaceSocket | null } = $props();

	let loadedWorkspaces = false;

	async function loadWorkspaces() {
		try {
			const xs = await workspaceStore.list();
			if (!ui.selectedWorkspaceId && xs.length > 0) {
				ui.selectedWorkspaceId = xs[0].id;
			}
		} catch { /* ignore */ }
	}

	$effect(() => {
		if (loadedWorkspaces) return;
		loadedWorkspaces = true;
		void loadWorkspaces();
	});

	// React to bumpReload() from destructive ops the WS doesn't broadcast
	// (run delete, workspace delete, etc.). Skip the initial 0 read.
	$effect(() => {
		const v = ui.reloadVersion;
		if (v === 0) return;
		void workspaceSocket?.refresh();
		void loadWorkspaces();
	});

	const runs = $derived(workspaceSocket?.recent ?? []);

	type Bucket = { label: string; items: RecentRun[] };
	const buckets = $derived.by<Bucket[]>(() => {
		const now = Date.now();
		const today: RecentRun[] = [];
		const yesterday: RecentRun[] = [];
		const earlier: RecentRun[] = [];
		const startToday = new Date(now);
		startToday.setHours(0, 0, 0, 0);
		const startYesterday = startToday.getTime() - 86400000;
		for (const r of runs) {
			const ts = (r.started_ns ?? 0) / 1e6;
			if (ts >= startToday.getTime()) today.push(r);
			else if (ts >= startYesterday) yesterday.push(r);
			else earlier.push(r);
		}
		return [
			{ label: "TODAY", items: today },
			{ label: "YESTERDAY", items: yesterday },
			{ label: "EARLIER", items: earlier },
		].filter((b) => b.items.length > 0);
	});

	// Tab state lives in `ui.sidebarTab` so the player-piano channel
	// can drive it. Was local component state; promoted for parity
	// with everything else an external driver should be able to
	// touch.
</script>

{#if ui.mobileNavOpen}
	<button
		type="button"
		aria-label="Close navigation"
		onclick={() => (ui.mobileNavOpen = false)}
		class="fixed inset-0 z-40 bg-black/50 lg:hidden"
	></button>
{/if}

<aside
	class="bg-card fixed inset-y-0 left-0 z-50 flex flex-col border-r transform transition-transform duration-200 lg:static lg:translate-x-0"
	style="width: {ui.sidebarWidth}px; min-width: 260px;"
	class:translate-x-0={ui.mobileNavOpen}
	class:-translate-x-full={!ui.mobileNavOpen}
	data-testid="sidebar"
>
	<span class="spine" aria-hidden="true"></span>
	<!-- LaunchButton moved to TopBar so the "+ New run" affordance lives
	     in the same place across timeline + prompts modes. -->
	<ActiveRunsStrip />

	<TabStrip
		flex="equal"
		ariaLabel="Sidebar"
		testid="sidebar-tabs"
		activeId={ui.sidebarTab}
		onSelect={(id) => (ui.sidebarTab = id as "runs" | "library")}
		tabs={[
			{ id: "runs", label: "Runs", testid: "tab-runs" },
			{ id: "library", label: "Library", testid: "tab-library" },
		]}
	/>

	{#if ui.sidebarTab === "runs"}
		<div class="dash-runlist" data-testid="run-list">
			{#if !workspaceSocket}
				<p class="empty">Pick a workspace.</p>
			{:else if runs.length === 0}
				<p class="empty">No runs yet.</p>
			{:else}
				{#each buckets as b (b.label)}
					<div class="bucket-lbl">{b.label}</div>
					{#each groupByLoop(b.items) as g (g.kind === "loop" ? `loop:${g.loop_id}` : `run:${g.run.run_id}`)}
						<RunListItem group={g} />
					{/each}
				{/each}
			{/if}
		</div>
	{:else}
		<WorkspaceTree />
	{/if}
</aside>

<style>
	/* 1px accent rail across the top of the sidebar pane — matches the
	   spine treatment on cube-stage, prompts-view columns, and inspector
	   so every primary pane reads with the same accent strip. The aside
	   is `position: static` on desktop (Tailwind `lg:static`), so an
	   absolute-positioned spine wouldn't anchor cleanly without breaking
	   the mobile-overlay `position: fixed` mode. A 1px flex item costs
	   one pixel of vertical space and works in both modes. */
	.spine {
		flex: 0 0 1px;
		background: var(--accent);
		opacity: var(--opacity-strong);
	}
</style>
