<script lang="ts">
	import type { RunEvent } from "$lib/api";
	import { px } from "$lib/timeline/scale.svelte";
	import { eventKey } from "$lib/events";

	interface Props { events: RunEvent[]; }
	let { events }: Props = $props();

	const COLOR: Record<string, string> = {
		run_start: "var(--status-ok)",
		run_end: "var(--status-cancel)",
		provider_init: "var(--status-live)",
		error: "var(--status-error)",
	};

	const marks = $derived.by(() =>
		events
			.filter((e) => e.kind in COLOR)
			.map((e) => ({
				x: px(e.ts_ns),
				key: eventKey(e),
				color: COLOR[e.kind] ?? "var(--text-muted)",
			}))
	);
</script>

<div class="tk" data-testid="marker-track">
	{#each marks as m (m.key)}
		<span class="mk" style:left={`${m.x}px`} style:background={m.color}></span>
	{/each}
</div>

<style>
	.tk { position: relative; height: 24px; background: var(--surface-1); }
	.mk {
		position: absolute;
		top: 0; bottom: 0;
		width: 1px;
	}
</style>
