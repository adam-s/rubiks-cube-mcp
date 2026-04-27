<script lang="ts">
	import type { RunEvent, Workspace } from "$lib/api";
	import type { SocketStatus } from "$lib/realtime/socket.svelte";
	import { ui } from "$lib/stores/ui.svelte";
	import { workspaceStore } from "$lib/assets/WorkspaceStore";
	import { cn } from "$lib/utils";
	import { log, logErr } from "$lib/debug";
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
	// Tri-state: covers "still fetching", "loaded successfully", and
	// "fetch failed". A binary listLoaded flag conflates the first two
	// and leaves the menu wedged on `loading…` forever when the backend
	// is unreachable, with no way for the user to know what happened or
	// retry — the symptom that triggered this rewrite.
	let listStatus = $state<"loading" | "loaded" | "failed">("loading");
	let listError = $state<string | null>(null);
	let started = false;
	let menuOpen = $state(false);

	async function loadList() {
		listStatus = "loading";
		listError = null;
		log("TopBar.loadList", "fetch start");
		try {
			workspaces = await workspaceStore.list();
			listStatus = "loaded";
			log("TopBar.loadList", "ok", () => ({ n: workspaces.length }));
		} catch (e) {
			// Don't swallow — the timeline must record this so a user (or a
			// future ultrareview agent) can see why the menu is empty. The
			// failed state lets the template render an error item with a
			// retry instead of leaving the menu stuck on `loading…`.
			listStatus = "failed";
			listError = (e as Error).message || String(e);
			logErr("TopBar.loadList", "failed", e);
		}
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
		// Workspace creation moved to NewWorkspaceDialog (consistent with
		// LauncherDialog and the other shell-mounted dialogs). Closing the
		// menu first is intentional: the dialog is modal, so leaving the
		// dropdown open underneath would stack two layers of focus traps.
		menuOpen = false;
		ui.newWorkspaceDialogOpen = true;
	}

	function onMenuKey(e: KeyboardEvent) {
		if (e.key === "Escape") { menuOpen = false; }
	}

	function onDelete(e: MouseEvent, id: string) {
		// Hand off to the modal DeleteWorkspaceDialog. The 2-click "armed"
		// pattern that lived here was easy to fat-finger and silently
		// destroyed data (only `workspace.json` pre-fix; now full rmtree),
		// and offered no copy explaining what was about to disappear. The
		// modal is consistent with NewWorkspaceDialog and the launcher.
		e.stopPropagation();
		if (id === "default") return;
		menuOpen = false;
		ui.deleteWorkspaceTarget = id;
	}

	// React to deletes from elsewhere — keep the dropdown's list fresh.
	$effect(() => {
		void ui.reloadVersion;
		if (started) void loadList();
	});

	function onDocClick(e: MouseEvent) {
		// Use composedPath(), not target.closest(). When a click handler
		// inside the menu mutates the DOM (e.g. "+ New workspace" sets
		// creating=true and Svelte synchronously swaps the button for an
		// input), `e.target` is the now-detached button by the time this
		// document-level listener runs. `closest()` on a detached node
		// returns null — and we'd erroneously close the menu, exactly the
		// "nothing happens" the user reported. composedPath() captures
		// the path at dispatch time, so it still contains the switcher.
		const path = e.composedPath() as Array<EventTarget | null>;
		const insideSwitcher = path.some((n) =>
			n instanceof HTMLElement && n.dataset?.testid === "workspace-switcher",
		);
		log("TopBar.onDocClick", insideSwitcher ? "inside switcher (keep open)" : "outside (close menu)", () => ({
			targetTag: (e.target as HTMLElement | null)?.tagName ?? null,
			targetTestid: (e.target as HTMLElement | null)?.dataset?.testid ?? null,
			isConnected: (e.target as Node | null)?.isConnected ?? null,
		}));
		if (!insideSwitcher) menuOpen = false;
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
				{#if listStatus === "loading"}
					<div class="dash-ws-item dash-ws-loading" data-testid="workspace-loading">loading…</div>
				{:else if listStatus === "failed"}
					<div class="dash-ws-failed" data-testid="workspace-failed">
						<div class="dash-ws-failed-msg">couldn't reach backend</div>
						{#if listError}<div class="dash-ws-failed-detail" title={listError}>{listError}</div>{/if}
						<button
							type="button"
							class="dash-ws-retry"
							data-testid="workspace-retry"
							onclick={(e) => { e.stopPropagation(); void loadList(); }}
						>retry</button>
					</div>
				{:else}
					{#each workspaces as w (w.id)}
						<div class="dash-ws-row" data-testid="workspace-row-{w.id}">
							<button
								type="button"
								class="dash-ws-item dash-ws-pick"
								class:selected={w.id === ui.selectedWorkspaceId}
								onclick={() => pick(w.id)}
								data-testid="workspace-item-{w.id}"
								role="menuitem"
							>{w.name}</button>
							{#if w.id !== "default"}
								<button
									type="button"
									class="dash-ws-del"
									title={`delete ${w.id}`}
									onclick={(e) => onDelete(e, w.id)}
									data-testid="workspace-delete-{w.id}"
								>×</button>
							{/if}
						</div>
					{/each}
					<div class="dash-ws-sep"></div>
					<button
						type="button"
						class="dash-ws-item dash-ws-new"
						onclick={startCreate}
						data-testid="workspace-new"
						role="menuitem"
					>+ New workspace</button>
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
				{ui.selectedRunId && ui.activeRuns.has(ui.selectedRunId) ? "follow live · esc" : "back to run · esc"}
			</button>
		{/if}
		<span
			class={cn("inline-block h-2 w-2 rounded-full", dotClass)}
			title={status}
			data-testid="conn-dot"
		></span>
	</span>
</div>
