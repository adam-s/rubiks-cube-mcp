<script lang="ts">
	import type { RunEvent, Workspace } from "$lib/api";
	import type { SocketStatus } from "$lib/realtime/socket.svelte";
	import { ui } from "$lib/stores/ui.svelte";
	import { piano } from "$lib/realtime/pianoController.svelte";
	import { workspaceStore } from "$lib/assets/WorkspaceStore";
	import { log, logErr } from "$lib/debug";
	import { Menu } from "lucide-svelte";
	import ViewToggle from "$lib/components/shell/ViewToggle.svelte";
	import LaunchButton from "$lib/components/sidebar/LaunchButton.svelte";
	import EmergencyStopButton from "$lib/components/topbar/EmergencyStopButton.svelte";
	import SpendChip from "$lib/components/topbar/SpendChip.svelte";

	interface Props {
		events: RunEvent[];
		status: SocketStatus;
	}
	let { events, status }: Props = $props();

	const dotColor = $derived(
		status === "live"
			? "var(--status-ok)"
			: status === "connecting" || status === "reconnecting"
				? "var(--status-warn)"
				: "var(--status-error)"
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
			if (!ui.selectedWorkspaceId && workspaces.length > 0) {
				ui.selectedWorkspaceId = workspaces.find((w) => w.id === "default")?.id ?? workspaces[0].id;
			}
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

	// Single mount-or-reload effect. Tracks `ui.reloadVersion` so external
	// mutations (workspace create/delete elsewhere) refresh the menu, but
	// `started` gates the very-first run so we don't double-fetch on mount.
	// The previous shape — two adjacent effects, one for mount and one for
	// reload — fired loadList() twice on cold load because the second
	// effect's tracked dependency was already true after the first set.
	$effect(() => {
		void ui.reloadVersion;
		if (!started) {
			started = true;
			void loadList();
			return;
		}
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
	class="dash-topbar"
	data-testid="top-bar"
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
					<div class="dash-ws-list" data-testid="workspace-list">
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
					</div>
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

	{#if runLabel && ui.viewMode === "timeline"}
		<span class="text-muted-foreground">›</span>
		<span class="font-mono text-xs">{runLabel}</span>
	{/if}

	<!-- One canonical home for the "+ New run" affordance: inline in the
	     top bar next to the workspace switcher. Same placement in
	     timeline + prompts modes so muscle memory carries across. -->
	<div class="dash-topbar-launch" data-testid="topbar-launch-slot">
		<LaunchButton />
	</div>

	<span class="ml-auto flex items-center gap-2">
		<SpendChip />
		<EmergencyStopButton />
		{#if ui.selectedEventId}
			<button
				type="button"
				onclick={() => (ui.selectedEventId = null)}
				class="text-muted-foreground hover:text-foreground text-[10px] uppercase tracking-wider"
			>
				{ui.selectedRunId && ui.activeRuns.has(ui.selectedRunId) ? "follow live · esc" : "back to run · esc"}
			</button>
		{/if}
		<div class="dash-topbar-toggle" data-testid="topbar-view-toggle-slot">
			<ViewToggle />
		</div>
		<button
			type="button"
			class="follow-llm"
			class:on={ui.followLlm}
			aria-pressed={ui.followLlm}
			data-driving={piano.isDriving}
			onclick={() => (ui.followLlm = !ui.followLlm)}
			title={ui.followLlm
				? piano.isDriving
					? "An LLM is driving the dashboard — click to stop following"
					: "Following LLM — dashboard auto-navigates with /ws/ui commands"
				: "Not following — LLM-issued navigation is ignored"}
			data-testid="follow-llm-toggle"
		>
			<!--
				The pulse layer flashes once per landed command. Re-mounting
				it via {#key piano.lastAppliedAt} retriggers the CSS animation
				on every change of the timestamp; the button stays mounted so
				the user's click target never disappears mid-drive.
			-->
			{#key piano.lastAppliedAt}
				<span class="follow-llm-pulse" aria-hidden="true"></span>
			{/key}
			{ui.followLlm ? "follow" : "manual"}
		</button>
		<span class="conn-status" data-status={status} title={`connection: ${status}`} data-testid="conn-status">
			<span class="conn-dot" style:background={dotColor} data-testid="conn-dot"></span>
			<span class="conn-label">{status}</span>
		</span>
	</span>
</div>

<style>
	/* The ViewToggle was originally a full-width tab strip; inside the
	   topbar it's an inline pair of pills. Strip the bottom-rule and the
	   horizontal padding from the outer wrapper so it lines up with the
	   other inline controls (workspace switcher, conn dot). */
	.dash-topbar-toggle :global(.vt) {
		border-bottom: 0;
		padding: 0;
		background: transparent;
	}
	.dash-topbar-toggle :global(.vt-tab) {
		padding: 2px 8px;
	}
	/* The LaunchButton's default style is a full-width row meant for the
	   sidebar; in the topbar we want a compact inline button. Width auto,
	   no bottom-rule, transparent background so it blends with the bar. */
	.dash-topbar-launch :global(.lb) {
		width: auto;
		height: 22px;
		padding: 0 10px;
		background: transparent;
		border: 0;
		border-radius: 4px;
		color: var(--text-secondary);
	}
	.dash-topbar-launch :global(.lb):hover {
		background: var(--surface-3);
		color: var(--text-primary);
	}
	/* Follow-LLM toggle: same density vocabulary as the view-toggle pills.
	   Visual cue is small — when "on" the chip lights up in accent so the
	   user can see at a glance whether the dashboard is being driven. */
	.follow-llm {
		font-family: "JetBrains Mono", ui-monospace, monospace;
		font-size: 10px;
		padding: 2px 8px;
		border: 1px solid var(--border-soft);
		border-radius: 4px;
		background: transparent;
		color: var(--text-muted);
		cursor: pointer;
		text-transform: lowercase;
		letter-spacing: 0.02em;
		position: relative;
		transition: color 80ms ease-out, border-color 80ms ease-out;
	}
	.follow-llm:hover { color: var(--text-secondary); border-color: var(--border); }
	.follow-llm.on { color: var(--accent); border-color: var(--accent); }
	/* Driver presence: while an LLM is actively pushing commands (within
	   the 2s window managed by pianoController), the chip rides up to
	   the brighter accent. Color-only — respects the motion vocabulary
	   ("transitions only touch background, opacity, border-color, fill").
	   When the window expires, it eases back. */
	.follow-llm.on[data-driving="true"] {
		color: var(--accent-strong);
		border-color: var(--accent-strong);
	}
	/* Per-command flash: a soft accent halo behind the chip that fades
	   out over 200ms. The {#key} block in TopBar.svelte re-mounts this
	   element on every command, retriggering the keyframe. Fires only
	   while the chip is in the driving state — no flash when followLlm
	   is off (noteApplied isn't called) or after the 2s window. */
	.follow-llm-pulse {
		position: absolute;
		inset: -1px;
		border-radius: 5px;
		background: var(--accent-soft);
		opacity: 0;
		pointer-events: none;
	}
	.follow-llm[data-driving="true"] .follow-llm-pulse {
		animation: follow-pulse 200ms ease-out;
	}
	.conn-status {
		display: inline-flex;
		align-items: center;
		gap: 5px;
		height: 20px;
		padding: 0 7px;
		border: 1px solid var(--border-soft);
		border-radius: 4px;
		color: var(--text-muted);
		font-family: "JetBrains Mono", ui-monospace, monospace;
		font-size: 10px;
		text-transform: lowercase;
	}
	.conn-dot {
		display: inline-block;
		width: 6px;
		height: 6px;
		border-radius: 999px;
	}
	.conn-status[data-status="live"] { color: var(--text-secondary); }
	@media (max-width: 620px) {
		.conn-label { display: none; }
		.conn-status { padding: 0 6px; }
	}
	@media (max-width: 480px) {
		.conn-status { display: none; }
	}
	@keyframes follow-pulse {
		0%   { opacity: 1; }
		100% { opacity: 0; }
	}
</style>
