<script lang="ts">
	import type { RecentRun } from "$lib/api";
	import { workspaceStore } from "$lib/assets/WorkspaceStore";
	import { ui } from "$lib/stores/ui.svelte";
	import type { WorkspaceSocket } from "$lib/realtime/socket.svelte";
	import ActiveRunsStrip from "./ActiveRunsStrip.svelte";
	import FilterChips from "./FilterChips.svelte";
	import RunRow from "./RunRow.svelte";
	import WorkspaceTree from "$lib/components/library/WorkspaceTree.svelte";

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
	const filtered = $derived.by(() => {
		const f = ui.sidebarFilters;
		return runs.filter((r) => {
			if (f.statuses.size > 0) {
				const live = ui.activeRuns.has(r.run_id);
				const effective = live ? "live" : r.status;
				if (!f.statuses.has(effective)) return false;
			}
			if (f.providers.size > 0) {
				const p = (r as unknown as { meta?: { provider?: string } }).meta?.provider;
				if (!p || !f.providers.has(p)) return false;
			}
			return true;
		});
	});

	type Bucket = { label: string; items: RecentRun[] };
	const buckets = $derived.by<Bucket[]>(() => {
		const now = Date.now();
		const today: RecentRun[] = [];
		const yesterday: RecentRun[] = [];
		const earlier: RecentRun[] = [];
		const startToday = new Date(now);
		startToday.setHours(0, 0, 0, 0);
		const startYesterday = startToday.getTime() - 86400000;
		for (const r of filtered) {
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
	class="bg-card fixed inset-y-0 left-0 z-50 flex w-[280px] flex-col border-r transform transition-transform duration-200 lg:static lg:translate-x-0"
	class:translate-x-0={ui.mobileNavOpen}
	class:-translate-x-full={!ui.mobileNavOpen}
	data-testid="sidebar"
>
	<!-- LaunchButton moved to TopBar so the "+ New run" affordance lives
	     in the same place across timeline + prompts modes. -->
	<ActiveRunsStrip />

	<div class="dash-tabs">
		<button
			type="button"
			class="dash-tab"
			class:active={ui.sidebarTab === "runs"}
			onclick={() => (ui.sidebarTab = "runs")}
			data-testid="tab-runs"
		>Runs</button>
		<button
			type="button"
			class="dash-tab"
			class:active={ui.sidebarTab === "library"}
			onclick={() => (ui.sidebarTab = "library")}
			data-testid="tab-library"
		>Library</button>
	</div>

	{#if ui.sidebarTab === "runs"}
		<FilterChips />
		<div class="flex-1 overflow-y-auto px-1 pb-2" data-testid="run-list">
			{#if !workspaceSocket}
				<p class="text-muted-foreground px-2 text-xs">Pick a workspace.</p>
			{:else if filtered.length === 0}
				<p class="text-muted-foreground px-2 py-2 text-xs">No runs match.</p>
			{:else}
				{#each buckets as b (b.label)}
					<div class="text-muted-foreground px-2 pb-0.5 pt-2 text-[10px] tracking-wide">{b.label}</div>
					<div class="flex flex-col gap-0.5">
						{#each b.items as r (r.run_id)}
							<RunRow
								run={r}
								active={ui.focused?.kind === "run" && ui.focused.id === r.run_id}
								live={ui.activeRuns.has(r.run_id)}
							/>
						{/each}
					</div>
				{/each}
			{/if}
		</div>
	{:else}
		<WorkspaceTree />
	{/if}
</aside>
