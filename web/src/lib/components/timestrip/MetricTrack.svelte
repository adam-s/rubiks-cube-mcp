<script lang="ts">
	import type { RunEvent } from "$lib/api";
	import { px, timeline } from "$lib/timeline/scale.svelte";
	import { hammingDistance } from "$lib/cube";

	interface Props {
		events: RunEvent[];
		height?: number;
	}
	let { events, height = 24 }: Props = $props();

	const series = $derived.by(() => {
		const out: { x: number; v: number }[] = [];
		for (const e of events) {
			if (e.kind === "tool_call" && typeof e.result_state === "string" && e.result_state.length === 54) {
				out.push({ x: px(e.ts_ns), v: hammingDistance(e.result_state) });
			}
		}
		return out;
	});

	const MAX = 24;

	const path = $derived.by(() => {
		if (series.length === 0) return "";
		const w = timeline.range[1] - timeline.range[0];
		// Step-after path. Start at left edge with first value.
		const yOf = (v: number) => height - 2 - (Math.min(MAX, v) / MAX) * (height - 4);
		let d = `M0,${yOf(series[0].v)}`;
		for (let i = 0; i < series.length; i++) {
			const p = series[i];
			d += ` L${p.x},${yOf(i === 0 ? series[0].v : series[i - 1].v)}`;
			d += ` L${p.x},${yOf(p.v)}`;
		}
		d += ` L${w},${yOf(series[series.length - 1].v)}`;
		return d;
	});

	const fillPath = $derived.by(() => {
		if (!path) return "";
		const w = timeline.range[1] - timeline.range[0];
		return `${path} L${w},${height} L0,${height} Z`;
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
