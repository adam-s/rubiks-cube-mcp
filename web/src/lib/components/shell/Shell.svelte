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

	let socket = $state<SessionSocket | null>(null);

	$effect(() => {
		const p = ui.selectedProjectId;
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
			<div class="flex flex-1 min-w-0 flex-col gap-3 overflow-hidden p-3">
				{#if hasFocusedRun && ui.selectedSessionId}
					<CubePanel events={focusEvents} />
					<TimeStrip events={focusEvents} />
					<div class="flex-1 min-h-0">
						<TraceTree events={focusEvents} />
					</div>
				{:else}
					<div class="flex flex-1 items-center justify-center text-sm text-muted-foreground">
						Pick a run from the sidebar.
					</div>
				{/if}
			</div>
			<Inspector events={focusEvents} />
		</div>
	</main>
</div>

{#if ui.launchDialogOpen}
	<LauncherDialog />
{/if}
