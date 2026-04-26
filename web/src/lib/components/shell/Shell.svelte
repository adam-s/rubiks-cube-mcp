<script lang="ts">
	import { ui } from "$lib/stores/ui.svelte";
	import { createSessionSocket, type SessionSocket } from "$lib/realtime/socket.svelte";
	import Sidebar from "$lib/components/sidebar/Sidebar.svelte";
	import TopBar from "$lib/components/topbar/TopBar.svelte";
	import CubePanel from "$lib/components/cube/CubePanel.svelte";
	import TimeStrip from "$lib/components/timestrip/TimeStrip.svelte";
	import TraceTree from "$lib/components/eventstream/TraceTree.svelte";
	import Inspector from "$lib/components/inspector/Inspector.svelte";
	import LauncherDialog from "$lib/components/launcher/LauncherDialog.svelte";
	import { log } from "$lib/debug";

	log("Shell.init", "script ran", () => ({ launchOpen: ui.launchDialogOpen }));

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

	const events = $derived(socket ? socket.events : []);
	const status = $derived(socket ? socket.status : ("idle" as const));
	const focusEvents = $derived.by(() => {
		const runId = ui.selectedRunId;
		if (!runId) return events;
		return events.filter((event) => event.run_id === runId);
	});

	const hasFocusedRun = $derived(ui.focused?.kind === "run");

	function onKeydown(e: KeyboardEvent) {
		if (e.key === "Escape") {
			if (ui.mobileNavOpen) ui.mobileNavOpen = false;
			else if (ui.focused) ui.focused = null;
		}
	}
</script>

<svelte:window onkeydown={onKeydown} />

<div class="flex h-screen w-screen overflow-hidden">
	<Sidebar />
	<main class="flex h-full min-w-0 flex-1 flex-col overflow-hidden">
		<TopBar {events} {status} />
		<div class="flex flex-1 min-h-0 overflow-hidden">
			<div class="center-col flex flex-1 min-w-0 flex-col overflow-hidden">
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
					<div class="trace-slot ghost-slot" data-testid="empty-trace-slot"></div>
				{/if}
			</div>
			<Inspector events={focusEvents} />
		</div>
	</main>
</div>

{#if ui.launchDialogOpen}
	<LauncherDialog prefill={ui.launchPrefill ?? undefined} />
{/if}

<style>
	.center-col {
		background: var(--surface-1);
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
	.ghost-slot {
		opacity: 1;
	}
	.ghost-slot.time-slot { opacity: 0.35; pointer-events: none; }
	.ghost-slot.trace-slot { opacity: 0.35; }
</style>
