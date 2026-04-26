<script lang="ts">
	import type { RunEvent } from "$lib/api";
	import { ui } from "$lib/stores/ui.svelte";
	import { timeline, setDomainFromEvents, setRange, ns as nsAt } from "$lib/timeline/scale.svelte";
	import TimeStripHeader from "./TimeStripHeader.svelte";
	import TimeRuler from "./TimeRuler.svelte";
	import Playhead from "./Playhead.svelte";
	import MomentTrack from "./MomentTrack.svelte";
	import SpanTrack from "./SpanTrack.svelte";
	import MetricTrack from "./MetricTrack.svelte";
	import MarkerTrack from "./MarkerTrack.svelte";

	interface Props {
		events: RunEvent[];
	}
	let { events }: Props = $props();

	let mode = $state<"dopesheet" | "graph">("dopesheet");
	let bodyEl: HTMLDivElement | null = $state(null);
	let lastFrame = 0;
	let raf = 0;

	$effect(() => {
		setDomainFromEvents(events);
		// Initialize currentT to start when a run is first focused.
		if (ui.currentT === null && events.length > 0) {
			ui.currentT = events[0].ts_ns;
		}
	});

	$effect(() => {
		if (!bodyEl) return;
		const el = bodyEl;
		const ro = new ResizeObserver(() => {
			setRange(0, el.clientWidth);
		});
		ro.observe(el);
		setRange(0, el.clientWidth);
		return () => ro.disconnect();
	});

	// Auto-scrub RAF loop
	$effect(() => {
		if (!ui.playing) {
			if (raf) cancelAnimationFrame(raf);
			raf = 0;
			return;
		}
		lastFrame = performance.now();
		const tick = (now: number) => {
			const dt = now - lastFrame;
			lastFrame = now;
			const speed = ui.playbackSpeed;
			const cur = ui.currentT;
			const [, d1] = timeline.domain;
			if (cur === null) {
				ui.currentT = timeline.domain[0];
			} else {
				const next = cur + dt * 1e6 * speed;
				if (next >= d1) {
					ui.currentT = d1;
					ui.playing = false;
					return;
				}
				ui.currentT = next;
			}
			raf = requestAnimationFrame(tick);
		};
		raf = requestAnimationFrame(tick);
		return () => {
			if (raf) cancelAnimationFrame(raf);
			raf = 0;
		};
	});

	function snapPrev(times: number, t: number): number {
		const sorted = events.map((e) => e.ts_ns).sort((a, b) => a - b);
		let idx = -1;
		for (let i = 0; i < sorted.length; i++) {
			if (sorted[i] < t) idx = i; else break;
		}
		idx = Math.max(0, idx - (times - 1));
		return sorted[idx] ?? t;
	}
	function snapNext(times: number, t: number): number {
		const sorted = events.map((e) => e.ts_ns).sort((a, b) => a - b);
		let idx = sorted.length;
		for (let i = 0; i < sorted.length; i++) {
			if (sorted[i] > t) { idx = i; break; }
		}
		idx = Math.min(sorted.length - 1, idx + (times - 1));
		return sorted[idx] ?? t;
	}

	function onKeydown(e: KeyboardEvent) {
		if (events.length === 0) return;
		const tgt = e.target as HTMLElement | null;
		if (tgt && (tgt.tagName === "INPUT" || tgt.tagName === "TEXTAREA" || tgt.tagName === "SELECT")) return;
		const t = ui.currentT ?? events[0].ts_ns;
		if (e.key === " ") {
			e.preventDefault();
			ui.playing = !ui.playing;
		} else if (e.key === "ArrowLeft") {
			e.preventDefault();
			ui.currentT = snapPrev(e.shiftKey ? 10 : 1, t);
		} else if (e.key === "ArrowRight") {
			e.preventDefault();
			ui.currentT = snapNext(e.shiftKey ? 10 : 1, t);
		} else if (e.key === "Home") {
			e.preventDefault();
			ui.currentT = events[0].ts_ns;
		} else if (e.key === "End") {
			e.preventDefault();
			ui.currentT = events[events.length - 1].ts_ns;
		}
	}

	function clickRow(e: MouseEvent) {
		if (!bodyEl) return;
		const target = e.target as HTMLElement;
		if (target.closest("button")) return;
		const rect = bodyEl.getBoundingClientRect();
		ui.currentT = nsAt(e.clientX - rect.left);
	}

	const TRACKS = [
		{ id: "model", label: "model" },
		{ id: "tools", label: "tools" },
		{ id: "distance", label: "distance" },
		{ id: "markers", label: "markers" },
	];
</script>

<svelte:window onkeydown={onKeydown} />

<section class="strip" data-testid="timestrip">
	<TimeStripHeader {events} {mode} setMode={(m) => (mode = m)} />
	<div class="rows">
		<div class="thead">
			<div class="lhead"></div>
			<div class="ruler-wrap">
				<TimeRuler />
			</div>
		</div>
		{#if mode === "dopesheet"}
			{#each TRACKS as t (t.id)}
				<div class="trow">
					<div class="lhead">
						<span class="caret"></span>
						<span class="lbl">{t.label}</span>
					</div>
					<div class="track-body" data-track={t.id} onclick={clickRow} role="presentation">
						{#if t.id === "model"}
							<MomentTrack {events} />
						{:else if t.id === "tools"}
							<SpanTrack {events} />
						{:else if t.id === "distance"}
							<MetricTrack {events} />
						{:else if t.id === "markers"}
							<MarkerTrack {events} />
						{/if}
					</div>
				</div>
			{/each}
		{:else}
			<div class="trow graph">
				<div class="lhead"><span class="lbl">graph</span></div>
				<div class="track-body" style:height="120px">
					<MetricTrack {events} height={120} />
				</div>
			</div>
		{/if}
		<!-- shared body overlay; playhead sits in the gutter and spans full height -->
		<div bind:this={bodyEl} class="overlay" role="presentation">
			<Playhead {bodyEl} />
		</div>
	</div>
</section>

<style>
	.strip {
		display: flex;
		flex-direction: column;
		background: var(--surface-1);
		border: 1px solid var(--border-soft);
		font-family: -apple-system, "Inter", system-ui, sans-serif;
		color: var(--text-primary);
	}
	.rows {
		position: relative;
	}
	.thead {
		display: flex;
		align-items: stretch;
		background: var(--grid-bg);
	}
	.trow {
		display: flex;
		align-items: stretch;
		border-bottom: 1px solid var(--border-soft);
	}
	.trow:last-of-type { border-bottom: 0; }
	.lhead {
		flex: 0 0 80px;
		display: flex;
		align-items: center;
		gap: 4px;
		padding: 0 8px;
		background: var(--surface-2);
		border-right: 1px solid var(--border-soft);
		color: var(--text-secondary);
		font-size: 11px;
	}
	.caret { width: 8px; height: 8px; }
	.lbl { font-family: "JetBrains Mono", ui-monospace, monospace; }
	.ruler-wrap { flex: 1; min-width: 0; }
	.track-body {
		flex: 1;
		min-width: 0;
		position: relative;
		background-image:
			linear-gradient(to right, var(--grid-minor) 1px, transparent 1px);
		background-size: 40px 100%;
		background-color: var(--surface-1);
	}
	.overlay {
		position: absolute;
		left: 80px;
		right: 0;
		top: 0;
		bottom: 0;
		pointer-events: none;
	}
</style>
