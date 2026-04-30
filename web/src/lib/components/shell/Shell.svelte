<script lang="ts">
	import { ui } from "$lib/stores/ui.svelte";
	import {
		createSessionSocket,
		createUiSocket,
		createWorkspaceSocket,
		type SessionSocket,
		type UiSocket,
		type WorkspaceSocket,
	} from "$lib/realtime/socket.svelte";
	import Sidebar from "$lib/components/sidebar/Sidebar.svelte";
	import TopBar from "$lib/components/topbar/TopBar.svelte";
	import CubePanel from "$lib/components/cube/CubePanel.svelte";
	import TimeStrip from "$lib/components/timestrip/TimeStrip.svelte";
	import TraceTree from "$lib/components/eventstream/TraceTree.svelte";
	import Inspector from "$lib/components/inspector/Inspector.svelte";
	import LauncherDialog from "$lib/components/launcher/LauncherDialog.svelte";
	import NewWorkspaceDialog from "$lib/components/topbar/NewWorkspaceDialog.svelte";
	import DeleteWorkspaceDialog from "$lib/components/topbar/DeleteWorkspaceDialog.svelte";
	import PromptsView from "$lib/components/prompts/PromptsView.svelte";
	import DocsView from "$lib/components/docs/DocsView.svelte";
	import CreateWizard from "$lib/components/wizard/CreateWizard.svelte";
	import { log } from "$lib/debug";

	log("Shell.init", "script ran", () => ({ launchOpen: ui.launchDialogOpen }));

	// Fires every time launchDialogOpen flips. The transition false→true is
	// the moment Shell decides to render LauncherDialog; if this log appears
	// without a subsequent LauncherDialog.init / Dialog.wrapper.init line,
	// the bug is upstream of bits-ui (Shell never mounts the child).
	$effect(() => {
		log("Shell.launchOpen.effect", "ran", () => ({ open: ui.launchDialogOpen }));
	});

	let socket = $state<SessionSocket | null>(null);

	$effect(() => {
		const p = ui.selectedWorkspaceId;
		const s = ui.selectedSessionId;
		if (!p || !s) {
			socket = null;
			return;
		}
		const sock = createSessionSocket(p, s);
		socket = sock;
		return () => {
			sock.disconnect();
		};
	});

	// The workspace socket is hoisted from Sidebar so its lifetime tracks
	// `selectedWorkspaceId` directly, not the timeline-view conditional that
	// mounts Sidebar. Pre-fix: in prompts view (no Sidebar) the socket was
	// never created, so workspace events from another tab/CLI/MCP never
	// propagated — `prompt_changed` / `agent_changed` / `run_changed`
	// silently dropped, and `ui.bumpReload()` only fired on local actions.
	let workspaceSocket = $state<WorkspaceSocket | null>(null);

	// Player-piano: one un-scoped UI command channel per dashboard tab.
	// Lives for the full Shell lifetime. The dispatcher inside the
	// socket reads `ui.followLlm` per-message, so toggling follow-mode
	// off doesn't tear down the socket — commands keep arriving and
	// are simply no-op'd until the user toggles back on.
	$effect(() => {
		const sock: UiSocket = createUiSocket();
		return () => sock.disconnect();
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

	const events = $derived(socket ? socket.events : []);
	const status = $derived(socket ? socket.status : ("idle" as const));
	const focusEvents = $derived.by(() => {
		const runId = ui.selectedRunId;
		if (!runId) return events;
		return events.filter((event) => event.run_id === runId);
	});

	// "Has a run loaded" must NOT depend on focus.kind — clicking an event
	// (e.g. a span bar in the dopesheet) sets focused.kind="event" but the
	// run is still loaded (selectedRunId stays set) and the timestrip /
	// cube / trace must keep their events. Earlier this checked
	// `focused?.kind === "run"`, which made the entire center column
	// remount with `events=[]` whenever a clip was clicked — emptying the
	// dopesheet and snapping the timecode to absolute ns. Drive the
	// branch from selectedRunId instead.
	const hasFocusedRun = $derived(!!ui.selectedRunId);

	$effect(() => {
		try { log("Shell.hasFocusedRun.effect", "derived flipped", () => ({ hasFocusedRun, focusedKind: ui.focused?.kind, runId: ui.selectedRunId, sessionId: ui.selectedSessionId })); } catch {}
	});

	// Empty-state branch log — fires whenever the {#if hasFocusedRun && sessionId}
	// flips. Pairs with the `.center-col` layout dump in `_steps/center-col-probe.mjs`
	// so a regression where the bottom third (.trace-slot) collapses to 0px
	// is visible in the timeline as `slotMode="empty"` plus a layout
	// measurement showing trace-slot.height === 0.
	$effect(() => {
		try {
			const slotMode = (hasFocusedRun && ui.selectedSessionId) ? "live" : "empty";
			log("Shell.centerCol.slotMode", "branch", () => ({ slotMode, hasFocusedRun, sessionId: ui.selectedSessionId }));
		} catch {}
	});

	function onKeydown(e: KeyboardEvent) {
		// Cmd-K (Mac) / Ctrl-K (everywhere else) opens the launcher — global
		// shortcut, available from any focus that doesn't intercept it. Skip
		// if a text input owns focus (the user is typing K into a search box,
		// run-notes textarea, etc.), or if a dialog is already open (so we
		// don't stack two launchers).
		if ((e.metaKey || e.ctrlKey) && (e.key === "k" || e.key === "K")) {
			const tgt = e.target as HTMLElement | null;
			const tag = tgt?.tagName;
			if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || tgt?.isContentEditable) return;
			if (document.querySelector('[data-slot="dialog-content"]')) return;
			e.preventDefault();
			// Wizard reads active context to enter at the deepest pre-satisfied step.
			ui.openWizard();
			return;
		}
		// Cmd/Ctrl-Shift-P toggles the center-column view (timeline ↔ prompts).
		if ((e.metaKey || e.ctrlKey) && e.shiftKey && (e.key === "p" || e.key === "P")) {
			const tgt = e.target as HTMLElement | null;
			const tag = tgt?.tagName;
			if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || tgt?.isContentEditable) return;
			if (document.querySelector('[data-slot="dialog-content"]')) return;
			e.preventDefault();
			ui.toggleViewMode();
			return;
		}
		if (e.key !== "Escape") return;
		// When a bits-ui Dialog (Launcher / NewVersion / AgentForm / Compare) is
		// open it owns Esc — closing the dialog. Don't also clear focus, or
		// closing an Edit dialog would dismiss the underlying agent inspector.
		if (document.querySelector('[data-slot="dialog-content"]')) return;
		if (ui.mobileNavOpen) { ui.mobileNavOpen = false; return; }
		if (ui.focused?.kind === "event" && ui.selectedRunId) {
			// Step back to the parent run instead of clearing — matches the
			// TopBar's "back to run · esc" affordance.
			ui.focused = {
				kind: "run",
				id: ui.selectedRunId,
				session_id: ui.selectedSessionId ?? undefined,
				workspace: ui.selectedWorkspaceId ?? undefined,
			};
		} else if (ui.focused) {
			ui.focused = null;
		}
	}
</script>

<svelte:window onkeydown={onKeydown} />

<div class="flex h-screen w-screen flex-col overflow-hidden">
	<!-- TopBar is hoisted to the full window width so the workspace
	     switcher + LaunchButton + ViewToggle sit at the same x in
	     both timeline and prompts modes. The sidebar (timeline-only)
	     lives BELOW the topbar, in the row that fills the remaining
	     vertical space. -->
	<TopBar {events} {status} />
	{#if ui.viewMode === "prompts"}
		<main class="flex min-h-0 flex-1 flex-col overflow-hidden" data-testid="shell-prompts">
			<PromptsView />
		</main>
	{:else if ui.viewMode === "docs"}
		<main class="flex min-h-0 flex-1 flex-col overflow-hidden" data-testid="shell-docs">
			<DocsView />
		</main>
	{:else}
		<div class="flex min-h-0 flex-1 overflow-hidden">
			<Sidebar {workspaceSocket} />
			<main class="flex min-w-0 flex-1 flex-col overflow-hidden" data-testid="shell-timeline">
				<div class="flex flex-1 min-h-0 overflow-hidden">
					<div class="center-col flex flex-1 min-w-0 flex-col overflow-hidden">
						<div class="view view-timeline" data-testid="view-timeline">
							{#if hasFocusedRun && ui.selectedSessionId}
								<div class="cube-slot">
									<CubePanel events={focusEvents} />
								</div>
								<div class="time-slot">
									<TimeStrip events={focusEvents} />
								</div>
								<div class="trace-slot">
									<TraceTree events={focusEvents} />
								</div>
							{:else}
								<div class="cube-slot ghost-slot" data-testid="empty-cube-slot">
									<CubePanel events={[]} ghost />
								</div>
								<div class="time-slot ghost-slot" data-testid="empty-time-slot">
									<TimeStrip events={[]} />
								</div>
								<div class="trace-slot ghost-slot" data-testid="empty-trace-slot">
									<div class="trace-empty-hint">event stream — pick a run to populate</div>
								</div>
							{/if}
						</div>
					</div>
					<Inspector events={focusEvents} />
				</div>
			</main>
		</div>
	{/if}
</div>

{#if ui.launchDialogOpen}
	<LauncherDialog prefill={ui.launchPrefill ?? undefined} />
{/if}

<CreateWizard />
<NewWorkspaceDialog />
<DeleteWorkspaceDialog />

<style>
	.center-col {
		background: var(--surface-1);
	}
	.view {
		flex: 1 1 auto;
		min-height: 0;
		display: flex;
		flex-direction: column;
		overflow: hidden;
	}
	.view.hidden {
		/* `display: none` so layout doesn't reserve space and CSS-driven
		   intrinsic sizes (cube panel measuring its container) collapse
		   correctly when the view comes back. State stays alive because
		   the components are still mounted; the CSS just hides them. */
		display: none;
	}
	.cube-slot {
		flex: 1 1 auto;
		min-height: 0;
		display: flex;
		border-bottom: 1px solid var(--border-soft);
	}
	.time-slot {
		flex: 0 0 auto;
		border-bottom: 1px solid var(--border-soft);
	}
	.time-slot :global(.strip) { border: 0; }
	.trace-slot {
		flex: 0 0 38%;
		min-height: 0;
		display: flex;
	}
	.trace-slot :global([data-testid="trace-tree"]) {
		flex: 1;
		border: 0;
	}
	.trace-empty-hint {
		flex: 1;
		display: flex;
		align-items: flex-start;
		justify-content: flex-start;
		padding: 12px 16px;
		font-family: "JetBrains Mono", ui-monospace, monospace;
		font-size: 11px;
		color: var(--text-secondary);
		opacity: 0.85;
	}
	.ghost-slot {
		opacity: 1;
	}
	.ghost-slot.time-slot { opacity: 0.35; pointer-events: none; }
	/* No-run empty state: keep the trace-slot's 38% height reserve so the
	   center column reads as three balanced rows (cube / timestrip / event
	   stream) instead of cube ballooning to 83% with the timestrip mashed
	   against the bottom edge — the previous `flex: 0 0 0` collapse made
	   the page look "sparse and weird" with the bottom third unrendered.
	   Ghosted opacity is enough to signal "no data yet" without redrawing
	   the layout the user already learned. */
	.ghost-slot.trace-slot { opacity: 0.35; }
</style>
