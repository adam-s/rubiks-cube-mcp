<script lang="ts">
	import { timeline, ns as nsAt, px as pxAt } from "$lib/timeline/scale.svelte";
	import { ui } from "$lib/stores/ui.svelte";

	interface Props {
		bodyEl: HTMLElement | null;
	}
	let { bodyEl }: Props = $props();

	const x = $derived.by(() => {
		const t = ui.currentT;
		if (t === null) return -9999;
		return pxAt(t);
	});

	const tag = $derived.by(() => {
		const t = ui.currentT;
		if (t === null) return "";
		const [d0] = timeline.domain;
		return `T+${Math.max(0, (t - d0) / 1e9).toFixed(3)}s`;
	});

	function onPointerDown(e: PointerEvent) {
		if (!bodyEl) return;
		(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
		const rect = bodyEl.getBoundingClientRect();
		ui.currentT = nsAt(e.clientX - rect.left);
	}
	function onPointerMove(e: PointerEvent) {
		if (!bodyEl || (e.buttons & 1) === 0) return;
		const rect = bodyEl.getBoundingClientRect();
		ui.currentT = nsAt(e.clientX - rect.left);
	}
</script>

{#if ui.currentT !== null && timeline.range[1] > 0}
	<div class="playhead" style:left={`${x}px`} data-testid="playhead">
		<div class="tag">{tag}</div>
		<div class="line"></div>
		<div
			class="hit"
			onpointerdown={onPointerDown}
			onpointermove={onPointerMove}
			role="presentation"
		></div>
	</div>
{/if}

<style>
	.playhead {
		position: absolute;
		top: 0;
		bottom: 0;
		width: 0;
		pointer-events: none;
		z-index: 5;
	}
	.line {
		position: absolute;
		top: 0;
		bottom: 0;
		left: -1px;
		width: 2px;
		background: var(--accent);
	}
	.hit {
		position: absolute;
		top: 0;
		bottom: 0;
		left: -2px;
		width: 5px;
		pointer-events: auto;
		cursor: ew-resize;
	}
	.tag {
		position: absolute;
		top: -1px;
		left: 2px;
		font-family: "JetBrains Mono", ui-monospace, monospace;
		font-size: 10px;
		color: var(--accent);
		background: var(--surface-0);
		padding: 0 3px;
		white-space: nowrap;
		font-variant-numeric: tabular-nums;
		pointer-events: none;
	}
</style>
