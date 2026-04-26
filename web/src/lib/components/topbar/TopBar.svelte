<script lang="ts">
	import type { RunEvent, Workspace } from "$lib/api";
	import type { SocketStatus } from "$lib/realtime/socket.svelte";
	import { ui } from "$lib/stores/ui.svelte";
	import { workspaceStore } from "$lib/assets/WorkspaceStore";
	import { cn } from "$lib/utils";
	import { Menu } from "lucide-svelte";

	interface Props {
		events: RunEvent[];
		status: SocketStatus;
	}
	let { events, status }: Props = $props();

	const dotClass = $derived(
		status === "live"
			? "bg-green-500"
			: status === "connecting" || status === "reconnecting"
				? "bg-yellow-500"
				: "bg-red-500"
	);

	const runLabel = $derived.by(() => {
		const id = ui.selectedRunId;
		if (!id) return null;
		const seen = new Set<string>();
		let idx = 0;
		for (const e of events) {
			const r = e.run_id ?? "";
			if (!r || seen.has(r)) continue;
			seen.add(r);
			idx++;
			if (r === id) return `run ${idx}`;
		}
		return `run …${id.slice(0, 6)}`;
	});

	let workspaces = $state<Workspace[]>([]);
	let listLoaded = $state(false);
	let started = false;
	let menuOpen = $state(false);
	let creating = $state(false);
	let newId = $state("");

	async function loadList() {
		try {
			workspaces = await workspaceStore.list();
			listLoaded = true;
		} catch { /* ignore */ }
	}

	$effect(() => {
		if (started) return;
		started = true;
		void loadList();
	});

	function toggleMenu() {
		menuOpen = !menuOpen;
		if (menuOpen) void loadList();
	}

	function pick(id: string) {
		ui.selectedWorkspaceId = id;
		menuOpen = false;
	}

	function startCreate() {
		creating = true;
		newId = "";
	}

	async function commitCreate() {
		const id = newId.trim();
		if (!id || !listLoaded) {
			creating = false;
			return;
		}
		try {
			await workspaceStore.create({ id, name: id });
			await loadList();
			ui.selectedWorkspaceId = id;
		} catch { /* ignore */ }
		creating = false;
		newId = "";
		menuOpen = false;
	}

	function onMenuKey(e: KeyboardEvent) {
		if (e.key === "Escape") { menuOpen = false; creating = false; }
	}

	function onDocClick(e: MouseEvent) {
		const target = e.target as HTMLElement;
		if (!target.closest?.("[data-testid='workspace-switcher']")) menuOpen = false;
	}

	$effect(() => {
		if (!menuOpen) return;
		document.addEventListener("click", onDocClick);
		return () => document.removeEventListener("click", onDocClick);
	});
</script>

<div
	class="bg-card flex items-center gap-1.5 border-b px-3 py-2 text-sm"
	data-testid="top-bar"
	title={ui.selectedSessionId ?? ""}
>
	<button
		type="button"
		aria-label="Open navigation"
		onclick={() => (ui.mobileNavOpen = true)}
		class="text-foreground -ml-1 mr-1 lg:hidden"
	>
		<Menu class="h-5 w-5" />
	</button>

	<div class="dash-ws-switcher" data-testid="workspace-switcher" onkeydown={onMenuKey} role="presentation">
		<button
			type="button"
			class="dash-ws-name"
			onclick={toggleMenu}
			data-testid="workspace-disclosure"
			aria-expanded={menuOpen}
		>
			<span>{ui.selectedWorkspaceId ?? "—"}</span>
			<span class="chev" aria-hidden="true">▾</span>
		</button>
		{#if menuOpen}
			<div class="dash-ws-menu" role="menu" data-testid="workspace-menu">
				{#if !listLoaded}
					<div class="dash-ws-item dash-ws-loading" data-testid="workspace-loading">loading…</div>
				{:else}
					{#each workspaces as w (w.id)}
						<button
							type="button"
							class="dash-ws-item"
							class:selected={w.id === ui.selectedWorkspaceId}
							onclick={() => pick(w.id)}
							data-testid="workspace-item-{w.id}"
							role="menuitem"
						>{w.name}</button>
					{/each}
					<div class="dash-ws-sep"></div>
					{#if creating}
					<input
						class="dash-ws-newinput"
						placeholder="workspace id"
						bind:value={newId}
						onkeydown={(e) => { if (e.key === "Enter") commitCreate(); else if (e.key === "Escape") { creating = false; } }}
						onblur={commitCreate}
						data-testid="workspace-new-input"
						autofocus
					/>
				{:else}
					<button
						type="button"
						class="dash-ws-item dash-ws-new"
						onclick={startCreate}
						data-testid="workspace-new"
						role="menuitem"
					>+ New workspace</button>
					{/if}
				{/if}
			</div>
		{/if}
	</div>

	{#if runLabel}
		<span class="text-muted-foreground">›</span>
		<span class="font-mono text-xs">{runLabel}</span>
	{/if}
	<span class="ml-auto flex items-center gap-2">
		{#if ui.selectedEventId}
			<button
				type="button"
				onclick={() => (ui.selectedEventId = null)}
				class="text-muted-foreground hover:text-foreground text-[10px] uppercase tracking-wider"
			>
				follow live · esc
			</button>
		{/if}
		<span
			class={cn("inline-block h-2 w-2 rounded-full", dotClass)}
			title={status}
			data-testid="conn-dot"
		></span>
	</span>
</div>
