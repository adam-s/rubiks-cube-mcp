<script lang="ts">
	import type { RecentRun, Workspace } from "$lib/api";
	import { workspaceStore } from "$lib/assets/WorkspaceStore";
	import { ui } from "$lib/stores/ui.svelte";
	import { createWorkspaceSocket, type WorkspaceSocket } from "$lib/realtime/socket.svelte";
	import { cn } from "$lib/utils";
	import LaunchButton from "./LaunchButton.svelte";
	import ActiveRunsStrip from "./ActiveRunsStrip.svelte";
	import FilterChips from "./FilterChips.svelte";
	import RunRow from "./RunRow.svelte";
	import LibraryList from "$lib/components/library/LibraryList.svelte";

	let workspaces = $state<Workspace[]>([]);
	let loadedWorkspaces = false;
	let workspaceSocket = $state<WorkspaceSocket | null>(null);
	let creatingNew = $state(false);
	let newId = $state("");

	async function loadWorkspaces() {
		try {
			const xs = await workspaceStore.list();
			workspaces = xs;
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

	$effect(() => {
		const ws = ui.selectedWorkspaceId;
		if (!ws) {
			workspaceSocket = null;
			return;
		}
		const sock = createWorkspaceSocket(ws);
		workspaceSocket = sock;
		return () => sock.disconnect();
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

	type Tab = "runs" | "library";
	let tab = $state<Tab>("runs");

	$effect(() => {
		if (tab === "library" && ui.librarySection === "runs") ui.librarySection = "prompts";
	});

	function onWorkspaceChange(e: Event) {
		const v = (e.currentTarget as HTMLSelectElement).value;
		if (v === "__new__") {
			creatingNew = true;
			return;
		}
		ui.selectedWorkspaceId = v || null;
	}

	async function createWorkspace() {
		const id = newId.trim();
		if (!id) {
			creatingNew = false;
			return;
		}
		try {
			await workspaceStore.create({ id, name: id });
			await loadWorkspaces();
			ui.selectedWorkspaceId = id;
		} catch { /* ignore */ }
		creatingNew = false;
		newId = "";
	}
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
	<div class="flex flex-col gap-2 border-b px-2 py-2">
		{#if creatingNew}
			<div class="flex gap-1">
				<input
					class="border-border bg-background flex-1 rounded-md border px-2 py-1 text-xs"
					placeholder="workspace id"
					bind:value={newId}
					onkeydown={(e) => { if (e.key === "Enter") createWorkspace(); else if (e.key === "Escape") { creatingNew = false; newId = ""; } }}
					data-testid="workspace-new-input"
				/>
				<button type="button" class="text-xs px-2" onclick={createWorkspace} data-testid="workspace-new-confirm">add</button>
			</div>
		{:else}
			<select
				class="border-border bg-background w-full rounded-md border px-2 py-1 text-xs"
				value={ui.selectedWorkspaceId ?? ""}
				onchange={onWorkspaceChange}
				data-testid="workspace-select"
			>
				{#each workspaces as w (w.id)}
					<option value={w.id}>{w.name}</option>
				{/each}
				<option value="__new__">+ New workspace…</option>
			</select>
		{/if}
		<LaunchButton />
	</div>

	<ActiveRunsStrip />

	<div class="flex border-b text-xs">
		<button
			type="button"
			class={cn(
				"flex-1 px-3 py-1.5",
				tab === "runs" ? "border-b-2 border-primary font-medium" : "text-muted-foreground"
			)}
			onclick={() => (tab = "runs")}
			data-testid="tab-runs"
		>Runs</button>
		<button
			type="button"
			class={cn(
				"flex-1 px-3 py-1.5",
				tab === "library" ? "border-b-2 border-primary font-medium" : "text-muted-foreground"
			)}
			onclick={() => (tab = "library")}
			data-testid="tab-library"
		>Library</button>
	</div>

	{#if tab === "runs"}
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
		<LibraryList />
	{/if}
</aside>
