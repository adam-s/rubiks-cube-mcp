<script lang="ts">
	import CubeNet from "./CubeNet.svelte";
	import type { RunEvent } from "$lib/api";
	import { SOLVED } from "$lib/cube";
	import { ui } from "$lib/stores/ui.svelte";
	import { log } from "$lib/debug";

	interface Props {
		events: RunEvent[];
		ghost?: boolean;
	}
	let { events, ghost = false }: Props = $props();

	const facelet = $derived.by(() => {
		if (ghost) return SOLVED;
		const t = ui.currentT;
		let last: string | null = null;
		let toolCallSeen = 0;
		for (const e of events) {
			if (t !== null && e.ts_ns > t) break;
			if (e.kind === "tool_call") {
				toolCallSeen++;
				if (typeof e.result_state === "string" && e.result_state.length === 54) {
					last = e.result_state;
				}
			}
		}
		if (last) {
			log("CubePanel.facelet", "from tool_call.result_state", () => ({ eventsLen: events.length, toolCallSeen, ts_ns_lim: t, faceletEqualsSolved: last === SOLVED, faceletHead: last?.slice(0, 12) }));
			return last;
		}
		for (let i = events.length - 1; i >= 0; i--) {
			const e = events[i];
			if (t !== null && e.ts_ns > t) continue;
			if (typeof e.final_facelet === "string" && e.final_facelet.length === 54) {
				log("CubePanel.facelet", "from final_facelet", () => ({ eventsLen: events.length, toolCallSeen, ts_ns_lim: t, faceletEqualsSolved: e.final_facelet === SOLVED, faceletHead: (e.final_facelet as string).slice(0, 12) }));
				return e.final_facelet;
			}
		}
		log("CubePanel.facelet", "default SOLVED fallback", () => ({ eventsLen: events.length, toolCallSeen, ts_ns_lim: t }));
		return SOLVED;
	});

	// Map an end-of-run status to a status token. Lives outside the derived
	// to make the contract explicit: every endStatus we know maps to one
	// of --status-{ok,warn,error,cancel,live}; unknown statuses fall through
	// to text-secondary (a non-claim about success).
	function statusVar(endStatus: string): string {
		switch (endStatus) {
			case "solved":    return "var(--status-ok)";
			case "abandoned": return "var(--status-warn)";
			case "max_turns": return "var(--status-warn)";
			case "cancelled": return "var(--status-cancel)";
			case "error":     return "var(--status-error)";
			default:          return "var(--text-secondary)";
		}
	}

	const status = $derived.by<{ word: string; color: string }>(() => {
		if (ghost) return { word: "", color: "var(--text-muted)" };
		const runId = ui.selectedRunId;
		if (runId && ui.activeRuns.has(runId)) return { word: "live", color: "var(--status-live)" };
		let endStatus: string | null = null;
		for (let i = events.length - 1; i >= 0; i--) {
			const e = events[i];
			if (e.kind === "run_end" && typeof e.status === "string") { endStatus = e.status; break; }
		}
		// If the run ended, trust its status — don't conflate it with whatever
		// facelet the playhead happens to be on. (Earlier this fell through to
		// `facelet === SOLVED` when endStatus was unhandled, which made
		// max_turns runs falsely show "solved" at t=run_start.)
		if (endStatus) {
			return { word: endStatus.replace(/_/g, " "), color: statusVar(endStatus) };
		}
		if (facelet === SOLVED) return { word: "solved", color: "var(--status-ok)" };
		return { word: "scrambled", color: "var(--text-secondary)" };
	});
</script>

	<section class="cube-stage" data-testid="cube-panel" class:ghost>
		<span class="spine" aria-hidden="true"></span>
		<div class="viewport-bar" aria-hidden="true">
			<span>cube view</span>
			<span>{ghost ? "solved reference" : ""}</span>
		</div>
		<div class="net">
			<CubeNet facelet={facelet} />
		</div>
		<div class="axis-gizmo" aria-hidden="true">
			<span class="axis x">X</span>
			<span class="axis y">Y</span>
			<span class="axis z">Z</span>
		</div>
		{#if status.word}
			<div class="status" data-testid="cube-status" style:color={status.color}>{status.word}</div>
		{/if}
</section>

<style>
	.cube-stage {
		position: relative;
		display: flex;
		flex-direction: column;
		align-items: center;
			justify-content: center;
			gap: 6px;
			width: 100%;
			min-height: 0;
			flex: 1 1 auto;
			padding: 24px 0 4px;
			background:
				linear-gradient(var(--grid-minor) 1px, transparent 1px),
				linear-gradient(90deg, var(--grid-minor) 1px, transparent 1px),
				linear-gradient(var(--surface-1), var(--surface-1));
			background-size: var(--cube-grid-tile) var(--cube-grid-tile), var(--cube-grid-tile) var(--cube-grid-tile), 100% 100%;
			background-position: -1px -1px;
			overflow: hidden;
		}
		.spine {
			position: absolute;
			top: 0;
		left: 0;
		right: 0;
		height: 1px;
		background: var(--accent);
		opacity: var(--opacity-strong);
		}
		.cube-stage.ghost .spine { display: none; }
		.viewport-bar {
			position: absolute;
			top: 1px;
			left: 0;
			right: 0;
			height: var(--chrome-viewport-bar);
			display: flex;
			align-items: center;
			justify-content: space-between;
			padding: 0 8px;
			background: var(--surface-2);
			border-bottom: 1px solid var(--border-soft);
			font-family: var(--font-mono);
			font-size: 11px;
			color: var(--text-secondary);
			text-transform: lowercase;
			letter-spacing: 0;
		}
		.viewport-bar > span:last-child { color: var(--text-muted); }
		.net {
			display: flex;
			justify-content: center;
			align-items: center;
			min-height: 0;
		flex: 1 1 auto;
		width: 100%;
	}
	.net :global(svg) {
		display: block;
		height: 100%;
		max-height: 100%;
		width: auto;
		max-width: 95%;
		}
		.cube-stage.ghost .net { opacity: var(--opacity-faint); }
		.axis-gizmo {
			position: absolute;
			left: 10px;
			bottom: 10px;
			width: var(--cube-gizmo);
			height: var(--cube-gizmo);
			border-left: 1px solid var(--border-hard);
			border-bottom: 1px solid var(--border-hard);
			opacity: var(--opacity-strong);
			pointer-events: none;
		}
		.axis {
			position: absolute;
			font-family: var(--font-mono);
			font-size: 10px;
			line-height: 1;
		}
		.axis.x { right: -2px; bottom: -2px; color: var(--series-1); }
		.axis.y { left: -2px; top: -4px; color: var(--series-4); }
		.axis.z { right: 6px; top: 6px; color: var(--series-6); }
		.status {
			position: absolute;
			right: 8px;
			bottom: 8px;
			font-family: var(--font-mono);
			font-size: 11px;
			letter-spacing: 0.04em;
		text-transform: lowercase;
	}
</style>
