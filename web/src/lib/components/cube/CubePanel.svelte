<script lang="ts">
	import CubeNet from "./CubeNet.svelte";
	import type { RunEvent } from "$lib/api";
	import { SOLVED } from "$lib/cube";
	import { ui } from "$lib/stores/ui.svelte";

	interface Props {
		events: RunEvent[];
	}
	let { events }: Props = $props();

	const facelet = $derived.by(() => {
		const t = ui.currentT;
		let last: string | null = null;
		for (const e of events) {
			if (t !== null && e.ts_ns > t) break;
			if (e.kind === "tool_call" && typeof e.result_state === "string" && e.result_state.length === 54) {
				last = e.result_state;
			}
		}
		if (last) return last;
		// Fallback to final_facelet if we ran past run_end
		for (let i = events.length - 1; i >= 0; i--) {
			const e = events[i];
			if (t !== null && e.ts_ns > t) continue;
			if (typeof e.final_facelet === "string" && e.final_facelet.length === 54) return e.final_facelet;
		}
		return SOLVED;
	});

	const isSolved = $derived(facelet === SOLVED);

	const activeTool = $derived.by(() => {
		const t = ui.currentT;
		for (let i = events.length - 1; i >= 0; i--) {
			const e = events[i];
			if (t !== null && e.ts_ns > t) continue;
			if (e.kind === "tool_call" && typeof e.tool === "string") return e.tool;
		}
		return null;
	});
</script>

<section class="panel" data-testid="cube-panel">
	<header class="th">
		<span class="lbl">cube state</span>
		<div class="meta">
			{#if activeTool}<span class="tool">{activeTool}</span>{/if}
			<span class="status" class:ok={isSolved}>{isSolved ? "solved" : "scrambled"}</span>
		</div>
	</header>
	<div class="body">
		<CubeNet {facelet} />
	</div>
</section>

<style>
	.panel {
		background: var(--surface-1);
		border: 1px solid var(--border-soft);
		display: flex;
		flex-direction: column;
	}
	.th {
		height: 24px;
		display: flex;
		align-items: center;
		justify-content: space-between;
		padding: 0 8px;
		background: var(--surface-2);
		border-bottom: 1px solid var(--border-soft);
		color: var(--text-secondary);
		font-size: 11px;
	}
	.lbl { font-family: "JetBrains Mono", ui-monospace, monospace; }
	.meta { display: flex; gap: 8px; align-items: center; }
	.tool {
		font-family: "JetBrains Mono", ui-monospace, monospace;
		color: var(--text-primary);
	}
	.status { color: var(--text-muted); }
	.status.ok { color: var(--status-ok); }
	.body {
		display: flex;
		justify-content: center;
		padding: 6px;
	}
</style>
