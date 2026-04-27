<script lang="ts">
	import type { RunEvent } from "$lib/api";
	import { px } from "$lib/timeline/scale.svelte";
	import { ui } from "$lib/stores/ui.svelte";
	import { eventKey } from "$lib/events";
	import { eventSummary } from "$lib/eventDigest";
	import { log } from "$lib/debug";

	interface Props { events: RunEvent[]; }
	let { events }: Props = $props();

	const TOOL_SERIES: Record<string, string> = {
		apply_moves: "var(--series-6)",
		scramble: "var(--series-7)",
		solve_hint: "var(--series-8)",
		reset: "var(--series-3)",
		get_state: "var(--series-5)",
	};

	const bars = $derived.by(() =>
		events
			.filter((e) => e.kind === "tool_call")
			.map((e) => {
				const x0 = px(e.ts_ns);
				const latency = typeof e.latency_ms === "number" ? e.latency_ms : 0;
				const end = typeof e.ts_end_ns === "number" ? e.ts_end_ns : e.ts_ns + latency * 1e6;
				const x1 = px(end);
				const w = Math.max(6, x1 - x0);
				const tool = typeof e.tool === "string" ? e.tool : "tool";
				return {
					x: x0,
					w,
					key: eventKey(e),
					color: TOOL_SERIES[tool] ?? "var(--series-1)",
					tip: `${tool} · ${eventSummary(e, 60)}`,
					ev: e,
				};
			})
	);

	function focus(k: string, ts: number) {
		try { log("SpanTrack.focus", "bar clicked", () => ({ key: k, ts, focusedBefore: ui.focused?.kind, runId: ui.selectedRunId })); } catch {}
		ui.focused = { kind: "event", id: k };
		ui.currentT = ts;
		try { log("SpanTrack.focus", "after set", () => ({ key: k, focusedAfter: ui.focused?.kind, runId: ui.selectedRunId })); } catch {}
	}
</script>

<div class="tk" data-testid="span-track">
	{#each bars as b (b.key)}
		<button
			type="button"
			class="bar"
			style:left={`${b.x}px`}
			style:width={`${b.w}px`}
			style:background={b.color}
			onclick={() => focus(b.key, b.ev.ts_ns)}
			title={b.tip}
		></button>
	{/each}
</div>

<style>
	.tk { position: relative; height: 24px; background: var(--surface-1); }
	.bar {
		position: absolute;
		top: 4px;
		height: 16px;
		border: 0;
		padding: 0;
		cursor: pointer;
		opacity: 0.85;
	}
	.bar:hover { opacity: 1; }
</style>
