<script lang="ts">
	import { ui } from "$lib/stores/ui.svelte";
	import { timeline } from "$lib/timeline/scale.svelte";
	import { ChevronFirst, ChevronLast, ChevronLeft, ChevronRight, Play, Pause } from "lucide-svelte";
	import type { RunEvent } from "$lib/api";

	interface Props {
		events: RunEvent[];
		mode: "dopesheet" | "graph";
		setMode: (m: "dopesheet" | "graph") => void;
	}
	let { events, mode, setMode }: Props = $props();

	const currentIdx = $derived.by(() => {
		const t = ui.currentT;
		if (t === null) return -1;
		let idx = -1;
		for (let i = 0; i < events.length; i++) {
			if (events[i].ts_ns <= t) idx = i; else break;
		}
		return idx;
	});

	const timecode = $derived.by(() => {
		const t = ui.currentT;
		const [d0] = timeline.domain;
		if (ui.timecodeMode === "index") {
			const total = events.length;
			const i = Math.max(0, currentIdx + 1);
			return `event ${i}/${total}`;
		}
		const ns = (t ?? d0) - d0;
		const s = Math.max(0, ns / 1e9);
		return `T+${s.toFixed(3)}s`;
	});

	function jumpFirst() { if (events.length) ui.currentT = events[0].ts_ns; }
	function jumpLast() { if (events.length) ui.currentT = events[events.length - 1].ts_ns; }
	function step(dir: number) {
		if (!events.length) return;
		const t = ui.currentT ?? events[0].ts_ns;
		if (dir < 0) {
			let prev = events[0].ts_ns;
			for (const e of events) { if (e.ts_ns < t) prev = e.ts_ns; else break; }
			ui.currentT = prev;
		} else {
			for (const e of events) { if (e.ts_ns > t) { ui.currentT = e.ts_ns; return; } }
		}
	}
	function toggleMode() {
		ui.timecodeMode = ui.timecodeMode === "wall" ? "index" : "wall";
	}
	const speeds = [0.25, 0.5, 1, 2, 4];
</script>

<header class="th" data-testid="timestrip-header">
	<div class="left">
		<button type="button" class="tc" onclick={toggleMode} title="toggle timecode mode" data-testid="timecode">{timecode}</button>
		<div class="transport">
			<button type="button" class="ic" onclick={jumpFirst} aria-label="first" data-testid="tr-first"><ChevronFirst size="12" /></button>
			<button type="button" class="ic" onclick={() => step(-1)} aria-label="prev" data-testid="tr-prev"><ChevronLeft size="12" /></button>
			<button type="button" class="ic" onclick={() => (ui.playing = !ui.playing)} aria-label="play/pause" data-testid="tr-play">
				{#if ui.playing}<Pause size="12" />{:else}<Play size="12" />{/if}
			</button>
			<button type="button" class="ic" onclick={() => step(1)} aria-label="next" data-testid="tr-next"><ChevronRight size="12" /></button>
			<button type="button" class="ic" onclick={jumpLast} aria-label="last" data-testid="tr-last"><ChevronLast size="12" /></button>
		</div>
		<select
			class="speed"
			value={ui.playbackSpeed}
			onchange={(e) => (ui.playbackSpeed = Number((e.currentTarget as HTMLSelectElement).value))}
			data-testid="tr-speed"
		>
			{#each speeds as s (s)}
				<option value={s}>{s}×</option>
			{/each}
		</select>
	</div>
	<div class="right">
		<span class="hint" data-testid="key-hint">Space · ←/→ · Home/End</span>
		<button type="button" class="tab" class:on={mode === "dopesheet"} onclick={() => setMode("dopesheet")} data-testid="tr-mode-dope">Dopesheet</button>
		<button type="button" class="tab" class:on={mode === "graph"} onclick={() => setMode("graph")} data-testid="tr-mode-graph">Graph</button>
	</div>
</header>

<style>
	.th {
		height: 24px;
		display: flex;
		align-items: center;
		justify-content: space-between;
		padding: 0 6px;
		background: var(--surface-2);
		border-bottom: 1px solid var(--border-soft);
		color: var(--text-secondary);
		font-size: 11px;
	}
	.left, .right { display: flex; align-items: center; gap: 6px; }
	.tc {
		font-family: "JetBrains Mono", ui-monospace, monospace;
		font-variant-numeric: tabular-nums slashed-zero;
		color: var(--text-primary);
		background: transparent;
		border: 0;
		padding: 0 4px;
		cursor: pointer;
		font-size: 12px;
	}
	.transport { display: flex; gap: 0; }
	.ic {
		width: 20px; height: 20px;
		display: inline-flex; align-items: center; justify-content: center;
		background: transparent; border: 0;
		color: var(--text-secondary);
		cursor: pointer;
	}
	.ic:hover { background: var(--surface-3); color: var(--text-primary); }
	.speed {
		height: 20px;
		background: var(--surface-0);
		color: var(--text-primary);
		border: 1px solid var(--border-soft);
		font-family: "JetBrains Mono", ui-monospace, monospace;
		font-size: 11px;
		padding: 0 4px;
		border-radius: 2px;
	}
	.tab {
		background: transparent;
		border: 0;
		color: var(--text-muted);
		font-size: 11px;
		padding: 2px 6px;
		cursor: pointer;
	}
	.tab.on { color: var(--text-primary); border-bottom: 1px solid var(--accent); }
	.hint {
		font-family: "JetBrains Mono", ui-monospace, monospace;
		font-size: 11px;
		color: var(--text-muted);
		padding: 0 6px;
		letter-spacing: 0.02em;
	}
</style>
