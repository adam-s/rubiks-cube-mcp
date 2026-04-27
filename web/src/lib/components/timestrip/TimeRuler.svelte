<script lang="ts">
	import { timeline, ns as nsAt } from "$lib/timeline/scale.svelte";
	import { ui } from "$lib/stores/ui.svelte";

	const ticks = $derived.by(() => {
		const [d0, d1] = timeline.domain;
		const [r0, r1] = timeline.range;
		const width = r1 - r0;
		if (width <= 0 || d1 <= d0) return [] as { x: number; label: string; major: boolean }[];
		const span_s = (d1 - d0) / 1e9;
		// Choose major tick spacing in seconds so labels don't crowd
		const targets = [0.1, 0.25, 0.5, 1, 2, 5, 10, 30, 60, 120, 300];
		const minSpacingPx = 60;
		let stepS = targets[targets.length - 1];
		for (const t of targets) {
			if ((t / span_s) * width >= minSpacingPx) { stepS = t; break; }
		}
		const out: { x: number; label: string; major: boolean }[] = [];
		// Labels are RELATIVE to domain start (so the ruler reads
		// `0s, 10s, 20s, …` like the dopesheet timecode `T+66.5s`)
		// instead of absolute epoch seconds (`1777232110s, …`) — those
		// are dense, ugly, and break the Blender/AE convention.
		const d0_s = d0 / 1e9;
		const start = Math.floor(d0_s / stepS) * stepS;
		const end = (d1 / 1e9);
		for (let s = start; s <= end + stepS / 2; s += stepS) {
			const x = ((s * 1e9 - d0) / (d1 - d0)) * width;
			if (x < -2 || x > width + 2) continue;
			const rel = s - d0_s;
			const label = stepS >= 1 ? `${rel.toFixed(0)}s` : `${rel.toFixed(2)}s`;
			out.push({ x, label, major: true });
		}
		return out;
	});

	let el: HTMLDivElement | null = $state(null);

	function onPointerDown(e: PointerEvent) {
		if (!el) return;
		const rect = el.getBoundingClientRect();
		const x = e.clientX - rect.left;
		ui.currentT = nsAt(x);
		(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
	}
	function onPointerMove(e: PointerEvent) {
		if (!el || (e.buttons & 1) === 0) return;
		const rect = el.getBoundingClientRect();
		const x = e.clientX - rect.left;
		ui.currentT = nsAt(x);
	}
</script>

<div
	bind:this={el}
	class="ruler"
	role="slider"
	aria-label="time ruler"
	aria-valuenow={ui.currentT ?? 0}
	tabindex="0"
	onpointerdown={onPointerDown}
	onpointermove={onPointerMove}
	data-testid="time-ruler"
>
	{#each ticks as t, i (i)}
		<span class="tick" style:left={`${t.x}px`}></span>
		<span class="lbl" style:left={`${t.x + 2}px`}>{t.label}</span>
	{/each}
</div>

<style>
	.ruler {
		position: relative;
		height: 18px;
		background: var(--grid-bg);
		border-bottom: 1px solid var(--border-soft);
		cursor: crosshair;
		user-select: none;
		overflow: hidden;
	}
	.tick {
		position: absolute;
		bottom: 0;
		width: 1px;
		height: 6px;
		background: var(--grid-major);
	}
	.lbl {
		position: absolute;
		bottom: 1px;
		font-family: "JetBrains Mono", ui-monospace, monospace;
		font-size: 11px;
		color: var(--text-muted);
		font-variant-numeric: tabular-nums;
		pointer-events: none;
		white-space: nowrap;
	}
</style>
