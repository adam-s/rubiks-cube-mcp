<script lang="ts">
	import { ui } from "$lib/stores/ui.svelte";
	import { timeline } from "$lib/timeline/scale.svelte";
	import { ChevronFirst, ChevronLast, ChevronLeft, ChevronRight, Play, Pause, Repeat } from "lucide-svelte";
	import type { RunEvent } from "$lib/api";

	interface Props {
		events: RunEvent[];
	}
	let { events }: Props = $props();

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

	// Manual scrub: any user-initiated playhead jump from the transport
	// disengages live-follow, matching TimeStrip's keyboard / click-row
	// behavior. The badge below offers a one-click "rejoin live" path.
	function scrubTo(ns: number) {
		ui.autoFollow = false;
		ui.currentT = ns;
	}
	function jumpFirst() { if (events.length) scrubTo(events[0].ts_ns); }
	function jumpLast() { if (events.length) scrubTo(events[events.length - 1].ts_ns); }
	function step(dir: number) {
		if (!events.length) return;
		const t = ui.currentT ?? events[0].ts_ns;
		if (dir < 0) {
			let prev = events[0].ts_ns;
			for (const e of events) { if (e.ts_ns < t) prev = e.ts_ns; else break; }
			scrubTo(prev);
		} else {
			for (const e of events) { if (e.ts_ns > t) { scrubTo(e.ts_ns); return; } }
		}
	}
	function toggleMode() {
		ui.timecodeMode = ui.timecodeMode === "wall" ? "index" : "wall";
	}
	const speeds = [0.25, 0.5, 1, 2, 4];
	const hasEvents = $derived(events.length > 0);

	// Live = the run is still in flight (membership in the workspace
	// socket's activeRuns map). On run_end / run_cancelled the workspace
	// socket removes the id, this flips false, the LIVE badge disappears,
	// and the RAF loop pauses naturally at the final event.
	const live = $derived.by(() => {
		const id = ui.selectedRunId;
		return id !== null && ui.activeRuns.has(id);
	});

	function rejoinLive() {
		ui.autoFollow = true;
		if (events.length) ui.currentT = events[events.length - 1].ts_ns;
		ui.playing = true;
	}
</script>

<header class="th" data-testid="timestrip-header">
	<div class="left">
		<button type="button" class="tc" onclick={toggleMode} title="toggle timecode mode" data-testid="timecode">{timecode}</button>
		<div class="transport">
			<button type="button" class="ic" onclick={jumpFirst} disabled={!hasEvents} aria-label="first" data-testid="tr-first"><ChevronFirst size="12" /></button>
			<button type="button" class="ic" onclick={() => step(-1)} disabled={!hasEvents} aria-label="prev" data-testid="tr-prev"><ChevronLeft size="12" /></button>
			<button type="button" class="ic" onclick={() => (ui.playing = !ui.playing)} disabled={!hasEvents} aria-label="play/pause" data-testid="tr-play">
				{#if ui.playing}<Pause size="12" />{:else}<Play size="12" />{/if}
			</button>
			<button type="button" class="ic" onclick={() => step(1)} disabled={!hasEvents} aria-label="next" data-testid="tr-next"><ChevronRight size="12" /></button>
			<button type="button" class="ic" onclick={jumpLast} disabled={!hasEvents} aria-label="last" data-testid="tr-last"><ChevronLast size="12" /></button>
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
		<button
			type="button"
			class="ic"
			class:active={ui.replayMode}
			onclick={() => (ui.replayMode = !ui.replayMode)}
			aria-pressed={ui.replayMode}
			aria-label="replay mode"
			title="replay mode — every move animates fully"
			data-testid="tr-replay"
		><Repeat size="12" /></button>
	</div>
	<div class="right">
		{#if live}
			{#if ui.autoFollow}
				<span class="live-badge" data-testid="live-badge" title="Following the live tail — scrub to disengage">
					<span class="dot"></span>LIVE
				</span>
			{:else}
				<button type="button" class="rejoin" onclick={rejoinLive} data-testid="rejoin-live" title="Snap to the latest event and resume live tail">
					<span class="dot dim"></span>rejoin live
				</button>
			{/if}
		{/if}
		<span class="hint" data-testid="key-hint">Space · ←/→ · Home/End</span>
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
		/* Lock the width so growing digits / mode swap (T+0.001s →
		   T+66.505s, event 1/92 → event 92/92) can't push the transport
		   controls right. Right-align so glyphs grow leftward into the
		   reserved space — same convention AE / Blender use for their
		   time-counter slots. */
		min-width: 110px;
		text-align: right;
		display: inline-block;
		box-sizing: border-box;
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
	.ic:disabled { cursor: not-allowed; opacity: 0.38; }
	.ic:disabled:hover { background: transparent; color: var(--text-secondary); }
	.ic.active { background: var(--surface-3); color: var(--accent); }
	.ic.active:hover { color: var(--accent); }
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
	.hint {
		font-family: "JetBrains Mono", ui-monospace, monospace;
		font-size: 11px;
		color: var(--text-muted);
		padding: 0 6px;
		letter-spacing: 0.02em;
	}
	.live-badge, .rejoin {
		display: inline-flex; align-items: center; gap: 4px;
		font-family: "JetBrains Mono", ui-monospace, monospace;
		font-size: 10px;
		letter-spacing: 0.06em;
		padding: 1px 6px;
		border-radius: 2px;
	}
	.live-badge {
		color: var(--status-live, #ef4444);
		background: color-mix(in oklch, var(--status-live, #ef4444) 12%, transparent);
		border: 1px solid color-mix(in oklch, var(--status-live, #ef4444) 30%, transparent);
	}
	.rejoin {
		background: transparent;
		border: 1px solid var(--border-soft);
		color: var(--text-secondary);
		cursor: pointer;
	}
	.rejoin:hover { color: var(--text-primary); border-color: var(--border-strong, var(--border-soft)); }
	.dot {
		width: 6px; height: 6px; border-radius: 50%;
		background: var(--status-live, #ef4444);
		animation: pulse 1.4s ease-in-out infinite;
	}
	.dot.dim { background: var(--text-muted); animation: none; }
	@keyframes pulse {
		0%, 100% { opacity: 1; }
		50% { opacity: 0.35; }
	}
	@media (max-width: 720px) {
		.hint { display: none; }
		.tc { min-width: 86px; font-size: 11px; }
	}
</style>
