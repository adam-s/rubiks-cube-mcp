<script lang="ts">
	// Last-resort kill switch. Renders iff `ui.activeLoops.size > 0`
	// (no kill switch needed when no loops are running). One click →
	// POST `/api/loops/stop_all`. The plan justifies one-click here:
	// stopping is reversible (re-launchable) but every second of delay
	// while hunting for a confirm = real money.
	import { evolutionStore } from "$lib/assets/EvolutionStore";
	import { humanizeApiError } from "$lib/api";
	import { ui } from "$lib/stores/ui.svelte";
	import { log, logErr } from "$lib/debug";

	const visible = $derived(ui.activeLoops.size > 0);

	let inflight = $state(false);
	let lastResult = $state<string | null>(null);

	async function onClick() {
		if (inflight) return;
		inflight = true;
		lastResult = null;
		log("EmergencyStopButton.click", "stop_all firing", () => ({
			loops: ui.activeLoops.size,
		}));
		try {
			const res = await evolutionStore.stopAllGlobal();
			const stopped = res.stopped.length;
			const orphaned = res.orphaned.length;
			lastResult =
				orphaned > 0
					? `stopped ${stopped} run(s) · ${orphaned} ORPHANED`
					: `stopped ${stopped} run(s)`;
		} catch (e) {
			lastResult = humanizeApiError(e);
			logErr("EmergencyStopButton.click", "failed", e);
		} finally {
			inflight = false;
		}
	}
</script>

{#if visible}
	<button
		type="button"
		class="estop"
		class:inflight
		onclick={onClick}
		disabled={inflight}
		title={lastResult ?? "Stop every running loop in every workspace."}
		data-testid="emergency-stop"
	>
		{inflight ? "stopping…" : "STOP ALL"}
	</button>
{/if}

<style>
	/* Distinctive chrome treatment: red text on red border, mono caps —
	   visually distinct from neighbouring chips so a panicked user
	   doesn't have to read to find it. Always tabbable and reachable
	   from anywhere in the dashboard. */
	.estop {
		font-family: "JetBrains Mono", ui-monospace, monospace;
		font-size: 10px;
		letter-spacing: 0.04em;
		text-transform: uppercase;
		padding: 2px 10px;
		height: 22px;
		border: 1px solid var(--status-error, #c0392b);
		border-radius: 4px;
		background: transparent;
		color: var(--status-error, #c0392b);
		cursor: pointer;
		transition:
			background 80ms ease-out,
			color 80ms ease-out,
			border-color 80ms ease-out;
	}
	.estop:hover:not(:disabled) {
		background: var(--status-error, #c0392b);
		color: var(--text-on-strong, #fff);
	}
	.estop:focus-visible {
		outline: 2px solid var(--status-error, #c0392b);
		outline-offset: 1px;
	}
	.estop.inflight {
		opacity: 0.6;
		cursor: progress;
	}
</style>
