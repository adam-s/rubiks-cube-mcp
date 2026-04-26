<script lang="ts">
	import type { RunEvent } from "$lib/api";
	import { px } from "$lib/timeline/scale.svelte";
	import { ui } from "$lib/stores/ui.svelte";
	import { eventKey } from "$lib/events";
	import { eventSeverity } from "$lib/eventDigest";

	interface Props { events: RunEvent[]; }
	let { events }: Props = $props();

	const dots = $derived.by(() =>
		events
			.filter((e) => e.kind === "model_response")
			.map((e) => ({
				x: px(e.ts_ns),
				key: eventKey(e),
				color: eventSeverity(e) === "error" ? "var(--status-error)"
					: eventSeverity(e) === "warn" ? "var(--status-warn)"
					: "var(--status-ok)",
				ev: e,
			}))
	);

	function focus(k: string, ts: number) {
		ui.focused = { kind: "event", id: k };
		ui.currentT = ts;
	}
</script>

<div class="tk" data-testid="moment-track">
	{#each dots as d (d.key)}
		<button
			type="button"
			class="dot"
			style:left={`${d.x}px`}
			style:background={d.color}
			onclick={() => focus(d.key, d.ev.ts_ns)}
			title="model_response"
		></button>
	{/each}
</div>

<style>
	.tk { position: relative; height: 24px; background: var(--surface-1); }
	.dot {
		position: absolute;
		top: 9px;
		width: 6px;
		height: 6px;
		border: 0;
		padding: 0;
		transform: translateX(-50%);
		cursor: pointer;
	}
</style>
