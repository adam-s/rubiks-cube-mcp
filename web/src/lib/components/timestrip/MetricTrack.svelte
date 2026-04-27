<script lang="ts">
	import type { RunEvent } from "$lib/api";
	import { px } from "$lib/timeline/scale.svelte";
	import { hammingDistance } from "$lib/cube";

	interface Props {
		events: RunEvent[];
		height?: number;
	}
	let { events, height = 24 }: Props = $props();

	// Series of (x, v=hammingDistance) measurements for the chart. Two
	// notes about what's prepended / clipped:
	//
	//   1. The cube starts SOLVED at run_start — that is *known*, not
	//      "missing data". Prepending {x: px(run_start.ts_ns), v: 0}
	//      anchors the chart at the meaningful zero-floor and makes the
	//      initial scramble read as a big leap up (which is what it is)
	//      rather than a flat extrapolation of the post-scramble value
	//      backward to the timeline's left edge.
	//
	//   2. The path is clipped to [first_point.x, last_point.x] — no
	//      extrapolation forward past the last tool_call. Outside the
	//      run's span there's no measurement, and pretending the line
	//      continues lies about what we know.
	const series = $derived.by(() => {
		const out: { x: number; v: number }[] = [];
		const runStart = events.find((e) => e.kind === "run_start");
		if (runStart) out.push({ x: px(runStart.ts_ns), v: 0 });
		for (const e of events) {
			if (e.kind === "tool_call" && typeof e.result_state === "string" && e.result_state.length === 54) {
				out.push({ x: px(e.ts_ns), v: hammingDistance(e.result_state) });
			}
		}
		return out;
	});

	// Sparkline scaling — Y maps to the data's own extents, not a fixed
	// 0..MAX cube ceiling. Why: real runs spend most of their time in a
	// narrow band (a scramble at 41..44, or a solver descending 40 → 0).
	// A fixed 0..48 axis pinned the line to the top edge for non-solving
	// runs and wasted most of the row. Auto-scale lets the SHAPE of the
	// data fill the row — Tufte sparkline. The shape carries the trend;
	// the cube panel itself carries the absolute solved-or-not signal.
	const extents = $derived.by<{ lo: number; hi: number }>(() => {
		if (series.length === 0) return { lo: 0, hi: 0 };
		let lo = series[0].v;
		let hi = series[0].v;
		for (const p of series) {
			if (p.v < lo) lo = p.v;
			if (p.v > hi) hi = p.v;
		}
		return { lo, hi };
	});

	const path = $derived.by(() => {
		if (series.length === 0) return "";
		// span = 1 floor so a constant series doesn't divide-by-zero;
		// the resulting line sits at the bottom of the row, which is
		// the right place for "no variation, value didn't move".
		const span = Math.max(1, extents.hi - extents.lo);
		const yOf = (v: number) => height - 2 - ((v - extents.lo) / span) * (height - 4);
		// Start AT the first measurement (run_start with d=0, normally),
		// not at x=0. Step-after through the rest. Stop AT the last
		// measurement, not at x=w. No extrapolation in either direction.
		let d = `M${series[0].x},${yOf(series[0].v)}`;
		for (let i = 1; i < series.length; i++) {
			const p = series[i];
			d += ` L${p.x},${yOf(series[i - 1].v)}`;
			d += ` L${p.x},${yOf(p.v)}`;
		}
		return d;
	});

	const fillPath = $derived.by(() => {
		if (series.length === 0) return "";
		const first = series[0];
		const last = series[series.length - 1];
		return `${path} L${last.x},${height} L${first.x},${height} Z`;
	});
</script>

<div class="tk" style:height={`${height}px`} data-testid="metric-track">
	<svg width="100%" height={height} preserveAspectRatio="none">
		{#if path}
			<path d={fillPath} fill="var(--series-4)" opacity="0.08" />
			<path d={path} fill="none" stroke="var(--series-4)" stroke-width="1" vector-effect="non-scaling-stroke" />
		{/if}
	</svg>
</div>

<style>
	.tk { position: relative; background: var(--surface-1); }
	svg { display: block; position: absolute; inset: 0; }
</style>
