<script lang="ts">
	import type { RunEvent } from "$lib/api";
	import { ui } from "$lib/stores/ui.svelte";
	import { timeline, setDomainFromEvents, setRange, ns as nsAt, px as pxAt, zoomAround, playbackAdvanceNs } from "$lib/timeline/scale.svelte";
	import { log } from "$lib/debug";
	import { tick, untrack } from "svelte";
	import { SOLVED } from "$lib/cube";
	import CubeNet from "$lib/components/cube/CubeNet.svelte";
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

	// One thumbnail per *distinct* state change — i.e. each tool_call whose
	// result_state actually moves the cube vs the prior frame. Repeats
	// (no-op moves, get_state polls) collapse so the strip stays legible
	// even on long runs. An implicit SOLVED frame is prepended at run_start
	// so the user sees "before any move was made" alongside the deltas.
	const allStateThumbs = $derived.by(() => {
		const out: { ts_ns: number; facelet: string; key: string }[] = [];
		let prev = SOLVED;
		const runStart = events.find((e) => e.kind === "run_start");
		if (runStart) out.push({ ts_ns: runStart.ts_ns, facelet: SOLVED, key: "__start" });
		for (const e of events) {
			if (e.kind !== "tool_call") continue;
			const f = e.result_state;
			if (typeof f !== "string" || f.length !== 54) continue;
			if (f === prev) continue;
			out.push({ ts_ns: e.ts_ns, facelet: f, key: `${e.ts_ns}` });
			prev = f;
		}
		return out;
	});

	// Decimate adjacent thumbs that would visually overlap at the current
	// zoom. Each rendered CubeNet is THUMB_WIDTH_PX wide; if the next thumb
	// sits within that distance from the previously-emitted one, drop it.
	// As the user zooms in, dropped thumbs reappear; as they zoom out, the
	// densest clusters auto-thin so survivors stay full-size and readable.
	// First and last thumbs are always preserved so the run boundaries are
	// visible regardless of zoom.
	//
	// Mirrors the CSS token --strip-thumb-w. The duplication is read-only
	// (CSS owns the rendered width via .state-thumb / .hist-col widths;
	// this constant only drives the JS spacing math), so a one-line update
	// here when --strip-thumb-w changes is the contract.
	const THUMB_WIDTH_PX = 64;
	const stateThumbs = $derived.by(() => {
		const all = allStateThumbs;
		if (all.length <= 2) return all;
		const out: typeof all = [all[0]];
		let lastPx = pxAt(all[0].ts_ns);
		for (let i = 1; i < all.length - 1; i++) {
			const p = pxAt(all[i].ts_ns);
			if (p - lastPx >= THUMB_WIDTH_PX) {
				out.push(all[i]);
				lastPx = p;
			}
		}
		// Always emit the last thumb; if it would crowd the previous survivor,
		// pop the survivor so the run-end frame wins (it's the run's outcome).
		const lastThumb = all[all.length - 1];
		const lastThumbPx = pxAt(lastThumb.ts_ns);
		if (lastThumbPx - lastPx < THUMB_WIDTH_PX && out.length > 1) {
			out.pop();
		}
		out.push(lastThumb);
		return out;
	});

	// Sticker palette — read from the canonical face tokens in app.css so
	// CubeNet, the per-state histogram, and any future face-aware widget
	// share one source of truth. Python viz.py owns the cross-language
	// definition of the hex values.
	const FACE_COLORS: Record<string, string> = {
		U: "var(--face-U)", R: "var(--face-R)", F: "var(--face-F)",
		D: "var(--face-D)", L: "var(--face-L)", B: "var(--face-B)",
	};

	// Per-state face histograms: one column per state thumbnail, six
	// vertical bars per column (U/R/F/D/L/B), bar heights = correct/9.
	// Anchored on the same ts_ns as the matching thumbnail so the user
	// reads "thumb above shows the cube; bars below show how many cells
	// of each face are home" without any visual cognition gap.
	const histogramCols = $derived.by(() => {
		const letters = ["U", "R", "F", "D", "L", "B"];
		return stateThumbs.map((s) => {
			const bars: { letter: string; color: string; correct: number }[] = [];
			for (let i = 0; i < 6; i++) {
				let c = 0;
				for (let k = 0; k < 9; k++) {
					if (s.facelet[i * 9 + k] === SOLVED[i * 9 + k]) c++;
				}
				bars.push({ letter: letters[i], color: FACE_COLORS[letters[i]], correct: c });
			}
			return { ts_ns: s.ts_ns, key: s.key, bars };
		});
	});
	// Two refs to distinguish coordinate spaces:
	//   scrollEl  — the .time-rows scroll wrapper, viewport-sized. Used to
	//               attach wheel-zoom and to read viewport width.
	//   bodyEl    — the .overlay element inside the scrollable content,
	//               width = naturalWidth. Used by Playhead to map pointer
	//               x → content-space px so scroll position is automatic.
	let scrollEl: HTMLDivElement | null = $state(null);
	let bodyEl: HTMLDivElement | null = $state(null);
	let lastFrame = 0;
	let raf = 0;
	let effectRunCount = 0;

	$effect(() => {
		log("TimeStrip.domainEffect", "ran", () => ({ n: events.length }));
		setDomainFromEvents(events);
		// Initialize currentT when a run is first focused. Reads of ui.currentT
		// are wrapped in untrack() so a scrub/play tick that mutates currentT
		// does NOT retrigger this effect — without that, every playhead step
		// would call setDomainFromEvents() and undo the user's wheel-zoom.
		// For completed runs (any run_end seen) jump the playhead to the LAST
		// event so the user immediately sees the run's outcome (cube state,
		// final status, etc.) without having to scrub. For live or partial
		// runs, anchor to the first event so the tail-follow stays sensible.
		untrack(() => {
			if (ui.currentT === null && events.length > 0) {
				const ended = events.some((e) => e.kind === "run_end");
				ui.currentT = ended ? events[events.length - 1].ts_ns : events[0].ts_ns;
			}
		});
	});

	// Event-paced inner width: each event gets at least MIN_PX_PER_EVENT.
	// 64px is the exact width of one state thumbnail — i.e. each event
	// is allotted at minimum one full thumbnail's worth of horizontal
	// space, so the same per-event slot size holds whether the run has
	// 2 events or 200. Short runs that don't reach viewport width relax
	// to fill the visible area; long runs scroll horizontally. Lheads
	// stay sticky-left during scroll, so labels never disappear.
	const MIN_PX_PER_EVENT = 64;
	let viewportInner = $state(0);
	// `baseWidth` is the natural width at zoom = 1 (whole run fits the
	// viewport-or-event-density floor, whichever is larger). `naturalWidth`
	// scales it by the user's zoom — so 2× zoom doubles the content width
	// and the browser's scrollbar handle naturally halves.
	const baseWidth = $derived(
		Math.max(viewportInner, Math.max(1, events.length) * MIN_PX_PER_EVENT),
	);
	const naturalWidth = $derived(baseWidth * timeline.zoomFactor);

	$effect(() => {
		if (!scrollEl) return;
		const el = scrollEl;
		const ro = new ResizeObserver(() => {
			viewportInner = el.clientWidth - 80;
		});
		ro.observe(el);
		viewportInner = el.clientWidth - 80;
		return () => ro.disconnect();
	});

	$effect(() => {
		setRange(0, naturalWidth);
	});

	// Auto-follow during playback: park the playhead at ~70% of the
	// visible viewport (gives a look-ahead margin so the user sees what's
	// coming). Each frame, ease scrollLeft toward the ideal target — at
	// the RAF rate (~60Hz) this looks like a continuous, smooth track
	// instead of the jerky "snap on margin cross" that the previous
	// threshold-based version produced.
	//
	// Off-playback the idle correction ONLY fires when the playhead value
	// actually changed since the last effect run. Without that gate, a
	// re-render or resize that happens while the head is parked at d1
	// would snap scrollLeft forward and undo the user's manual scroll
	// back into the run — the symptom the user reported as "stroll back,
	// resets to the end on a tick."
	let lastFollowT: number | null = -1;
	$effect(() => {
		const el = scrollEl;
		const t = ui.currentT;
		const playing = ui.playing;
		if (!el || t === null) {
			lastFollowT = t;
			return;
		}
		const LHEAD = 80;
		const viewportW = el.clientWidth;
		const innerW = viewportW - LHEAD;
		if (innerW <= 0) {
			lastFollowT = t;
			return;
		}
		const headContentX = pxAt(t) + LHEAD;
		if (playing) {
			// Continuous track: 0.2 lerp gives a smooth catch-up curve,
			// reaches steady-state where scroll-rate == playhead-rate.
			const target = Math.max(0, headContentX - LHEAD - innerW * 0.7);
			el.scrollLeft = el.scrollLeft + (target - el.scrollLeft) * 0.2;
			lastFollowT = t;
			return;
		}
		// Idle: only correct on a real scrub (currentT moved). A bare
		// re-render with the same t doesn't fight the user's manual scroll.
		const moved = t !== lastFollowT;
		lastFollowT = t;
		if (!moved) return;
		const visibleLo = el.scrollLeft + LHEAD;
		const visibleHi = el.scrollLeft + viewportW;
		const margin = 60;
		if (headContentX > visibleHi - margin) {
			const target = Math.max(0, headContentX - LHEAD - innerW * 0.7);
			el.scrollLeft = target;
		} else if (headContentX < visibleLo + margin) {
			const target = Math.max(0, headContentX - LHEAD - innerW * 0.3);
			el.scrollLeft = target;
		}
	});

	// Auto-scrub RAF loop. Per-frame logs are intentionally absent — at 60Hz
	// they buried the timeline and shipped hundreds of /api/_debug/log batches
	// per playback. Boundary logs (entry/stopped/starting/rewind/reached end/
	// raf scheduled/cleanup) are kept; they fire on play-state transitions, so
	// the diagnostic anchors are still there without the steady-state noise.
	$effect(() => {
		effectRunCount += 1;
		const myRunId = effectRunCount;
		const playing = ui.playing;
		log("TimeStrip.playEffect", "entry", () => ({ runId: myRunId, playing, raf }));
		if (!playing) {
			if (raf) cancelAnimationFrame(raf);
			raf = 0;
			log("TimeStrip.playEffect", "stopped", () => ({ runId: myRunId }));
			return;
		}
		// Standard player behavior: pressing Play when the head is at or
		// past the end rewinds to start. Without this, focusing a completed
		// run (which now defaults the head to the run_end ts so the cube
		// shows the outcome) makes Play a no-op — the user reported it as
		// "stuck and won't play unless I move the wall clock timer".
		// Anchor on runBounds, NOT timeline.domain — domain shrinks with
		// wheel-zoom; using it here would rewind to the visible-window
		// start instead of the run start.
		{
			const cur = ui.currentT;
			const [r0, r1] = runBounds;
			if (cur === null || cur >= r1) {
				ui.currentT = r0;
				log("TimeStrip.playEffect", "rewind to start before play", () => ({ from: cur, to: r0 }));
			}
		}
		lastFrame = performance.now();
		// At 1× the whole RUN plays back over BASE_PLAYBACK_MS of wall
		// time — independent of zoom. Earlier this used timeline.domain,
		// which mutates when the user zooms with the scroll wheel; the
		// resulting bug was "the replay is not on the same scale in time
		// therefore moving faster" because zooming in would shrink the
		// span and slow the per-tick advance. Use runBounds so 1× means
		// the same thing across every zoom level.
		const BASE_PLAYBACK_MS = 6000;
		log("TimeStrip.playEffect", "starting", () => ({ runId: myRunId, lastFrame, runBounds, currentT: ui.currentT, speed: ui.playbackSpeed, basePlaybackMs: BASE_PLAYBACK_MS }));
		const tick = (now: number) => {
			const dt = now - lastFrame;
			lastFrame = now;
			const speed = ui.playbackSpeed;
			const cur = ui.currentT;
			const [r0, r1] = runBounds;
			const advance = playbackAdvanceNs(r1 - r0, dt, speed, BASE_PLAYBACK_MS);
			if (cur === null) {
				ui.currentT = r0;
			} else {
				const next = cur + advance;
				if (next >= r1) {
					ui.currentT = r1;
					ui.playing = false;
					log("TimeStrip.playEffect", "reached end, pausing", () => ({ runId: myRunId, next, r1 }));
					return;
				}
				ui.currentT = next;
			}
			raf = requestAnimationFrame(tick);
		};
		raf = requestAnimationFrame(tick);
		log("TimeStrip.playEffect", "raf scheduled", () => ({ runId: myRunId, raf }));
		return () => {
			log("TimeStrip.playEffect", "cleanup", () => ({ runId: myRunId, raf, playing: ui.playing }));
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

	// Wheel-zoom anchored at the cursor x. The natural-domain bounds clamp
	// zoom-out so the visible window stays inside the run — without that,
	// the last thumbnail would drift past the right edge and clip.
	// `passive: false` is required to call preventDefault; svelte:window
	// onwheel can't do that, so we register on bodyEl in an effect.
	const runBounds = $derived.by<[number, number]>(() => {
		if (events.length === 0) return [0, 0];
		return [events[0].ts_ns, events[events.length - 1].ts_ns];
	});

	$effect(() => {
		const el = scrollEl;
		const inner = bodyEl;
		if (!el || !inner) return;
		// Width of the sticky lhead column (matches CSS `--chrome-lhead`).
		// The track-body / overlay sit at `left: 80` inside the scroll
		// container, so any scrollLeft → cursor-viewport-x mapping has to
		// account for this offset.
		const LHEAD_PX = 80;
		const handler = async (e: WheelEvent) => {
			// Only intercept primary wheel-Y; let the user scroll horizontally
			// or two-finger-pan-X without hijacking the gesture.
			if (Math.abs(e.deltaY) < Math.abs(e.deltaX)) return;
			e.preventDefault();
			// Cursor x in TWO frames of reference:
			//   contentX  — relative to the inner naturalWidth content. Used
			//               to read the timestamp under the cursor and to
			//               compute the new content-x after zoom.
			//   viewportX — relative to the scroll viewport. The visible
			//               offset of the cursor that must stay invariant
			//               across the zoom.
			const innerRect = inner.getBoundingClientRect();
			const viewportRect = el.getBoundingClientRect();
			const cursorContentX = e.clientX - innerRect.left;
			const cursorViewportX = e.clientX - viewportRect.left;
			const factor = Math.exp(e.deltaY * 0.0015);
			const { newScrollContentX, zoomChanged } = zoomAround(cursorContentX, factor, baseWidth);
			if (!zoomChanged) return;
			// Wait one tick so the DOM reflects the new naturalWidth before
			// we set scrollLeft — otherwise the browser clamps to the old
			// (smaller) scrollWidth on zoom-in and we land at the wrong place.
			await tick();
			// Keep the timestamp under the cursor parked at the same
			// viewport-x. The +LHEAD_PX accounts for the sticky lhead
			// column that offsets the content's left edge inside scrollEl.
			el.scrollLeft = newScrollContentX - cursorViewportX + LHEAD_PX;
		};
		el.addEventListener("wheel", handler, { passive: false });
		return () => el.removeEventListener("wheel", handler);
	});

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
	<TimeStripHeader {events} />
	<div class="rows">
		<!-- Horizontally-scrollable timeline. Lheads stay sticky-left so
		     labels never disappear when the user scrolls a long run. -->
		<div class="time-rows" bind:this={scrollEl}>
		<div class="thead" style:width="{naturalWidth + 80}px">
			<div class="lhead"></div>
			<div class="ruler-wrap" style:width="{naturalWidth}px">
				<TimeRuler />
			</div>
		</div>
		{#each TRACKS as t (t.id)}
			<div class="trow" style:width="{naturalWidth + 80}px">
				<div class="lhead">
					<span class="lbl">{t.label}</span>
				</div>
				<div class="track-body" data-track={t.id} style:width="{naturalWidth}px" onclick={clickRow} role="presentation">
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

		<!-- Inline state thumbnails — one tiny CubeNet per distinct state
		     change, anchored to the event's ts_ns on the timeline. Lives
		     INSIDE .time-rows so the playhead vertical crosses through
		     them and they share the same x-axis as the tracks above. -->
		{#if events.length > 0 && stateThumbs.length > 0}
			<div class="trow states" style:width="{naturalWidth + 80}px" data-testid="timestrip-states-row">
				<div class="lhead"><span class="lbl">states</span></div>
				<div class="track-body states-body" style:width="{naturalWidth}px">
					{#each stateThumbs as t (t.key)}
						<button
							type="button"
							class="state-thumb"
							style:left={`${pxAt(t.ts_ns)}px`}
							title={`T+${((t.ts_ns - timeline.domain[0]) / 1e9).toFixed(3)}s`}
							onclick={() => (ui.currentT = t.ts_ns)}
							data-testid="state-thumb"
							data-ts-ns={t.ts_ns}
						>
							<CubeNet facelet={t.facelet} />
						</button>
					{/each}
				</div>
			</div>
			<!-- Per-state face histogram: one column per state thumbnail
			     with six bars (U/R/F/D/L/B) whose heights = correct/9.
			     Lines up vertically with the thumbnail above, scrolls
			     together. Reading down a column tells you "how many of
			     each face are home at this state"; reading across rows
			     shows the convergence pattern from scrambled → solved. -->
			<div class="trow faces-hist" style:width="{naturalWidth + 80}px" data-testid="timestrip-faces-hist">
				<div class="lhead"><span class="lbl">faces</span></div>
				<div class="track-body faces-hist-body" style:width="{naturalWidth}px">
					{#each histogramCols as col (col.key)}
						<div
							class="hist-col"
							style:left={`${pxAt(col.ts_ns)}px`}
							title={`T+${((col.ts_ns - timeline.domain[0]) / 1e9).toFixed(3)}s`}
							data-testid="hist-col"
							data-ts-ns={col.ts_ns}
						>
							{#each col.bars as b (b.letter)}
								<span
									class="hist-bar"
									class:full={b.correct === 9}
									style:background={b.color}
									style:height={`${(b.correct / 9) * 100}%`}
									title={`${b.letter}: ${b.correct}/9`}
								></span>
							{/each}
						</div>
					{/each}
				</div>
			</div>
		{/if}

		<!-- Shared body overlay; playhead spans the full timeline column
		     INSIDE the scrolled content, so its rect.left moves with
		     scrollLeft and click-to-scrub coords map directly to content-
		     space px without manual scroll-offset math. -->
		<div
			bind:this={bodyEl}
			class="overlay"
			role="presentation"
			style:width="{naturalWidth}px"
		>
			<Playhead {bodyEl} />
		</div>
		</div><!-- /.time-rows -->

	</div>
</section>

<style>
	.strip {
		display: flex;
		flex-direction: column;
		background: var(--surface-1);
		border: 1px solid var(--border-soft);
		font-family: var(--font-sans);
		color: var(--text-primary);
	}
	.rows {
		position: relative;
	}
	.time-rows {
		position: relative;
		overflow-x: auto;
		overflow-y: hidden;
		/* Scrollbar palette already inherited from app.css. */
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
	/* Sticky-left so labels stay visible while the track bodies scroll
	   horizontally. The drop-shadow gives a subtle "pinned column" hint
	   when content is scrolled past the lhead. */
	.lhead {
		flex: 0 0 var(--chrome-lhead);
		width: var(--chrome-lhead);
		box-sizing: border-box;
		overflow: hidden;
		display: flex;
		align-items: center;
		gap: 4px;
		padding: 0 8px;
		position: sticky;
		left: 0;
		z-index: var(--z-sticky);
		background: var(--surface-2);
		border-right: 1px solid var(--border-soft);
		color: var(--text-secondary);
		font-size: 11px;
	}
	.lbl { font-family: var(--font-mono); }
	.ruler-wrap {
		flex: 0 0 auto;
		min-width: 0;
	}
	.track-body {
		flex: 0 0 auto;
		min-width: 0;
		position: relative;
		/* Clip so a SpanTrack span whose right edge sits a few pixels past
		   the track's natural width can't widen the parent .time-rows and
		   trigger an unwanted horizontal scrollbar on short runs. */
		overflow: hidden;
		background-image:
			linear-gradient(to right, var(--grid-minor) 1px, transparent 1px);
		background-size: var(--strip-grid-tile) 100%;
		background-color: var(--surface-1);
	}
	.overlay {
		position: absolute;
		left: var(--chrome-lhead);
		top: 0;
		bottom: 0;
		pointer-events: none;
		/* Clip so the playhead's `.tag` text (positioned at left:2 relative
		   to the playhead) can't extend past the overlay's right edge and
		   widen .time-rows on a short run with the head at run_end. */
		overflow: hidden;
	}
	.states { border-top: 1px solid var(--border-soft); }
	.states-body {
		position: relative;
		height: var(--strip-states-h);
		background: var(--surface-1);
		overflow: hidden;
	}
	.state-thumb {
		position: absolute;
		top: 4px;
		bottom: 4px;
		/* Explicit width — matches `.hist-col`. Without this the absolutely
		   positioned button shrinks-to-fit the available space inside
		   `.states-body`'s overflow:hidden box, so a thumb whose intrinsic
		   right edge sits past the parent's right edge collapses to a
		   sliver (e.g. 42px instead of 64). The histogram column at the
		   same ts_ns kept its full width because `.hist-col` already
		   declares `width: var(--strip-thumb-w)` — leaving the visual:
		   "step goes missing on scroll" while its histogram bar is intact. */
		width: var(--strip-thumb-w);
		/* Centered on its timestamp; the -50% translate is bound to
		   strip-thumb-w via strip-thumb-center so the math stays in lock-
		   step if the thumb width is ever retuned. */
		transform: translateX(var(--strip-thumb-center));
		display: flex;
		align-items: center;
		padding: 0;
		background: var(--surface-2);
		border: 1px solid var(--border-soft);
		border-radius: var(--radius-md);
		cursor: pointer;
		transition: border-color var(--motion-snap) var(--ease-out), background var(--motion-snap) var(--ease-out), z-index 0s;
		overflow: hidden;
	}
	.state-thumb:hover {
		border-color: var(--accent);
		background: var(--surface-3);
		z-index: var(--z-raised);
	}
	.state-thumb :global(svg) {
		display: block;
		height: var(--strip-thumb-h);
		width: auto;
		pointer-events: none;
	}
	/* Per-state face histogram row — six vertical bars per column,
	   one column per visible state thumbnail. The column is centered
	   on the same ts_ns as its thumbnail (-32px translate matches the
	   .state-thumb transform), so the thumbnail and the bars below
	   read as one stack. */
	.faces-hist { border-top: 1px solid var(--border-soft); }
	.faces-hist-body {
		position: relative;
		height: var(--strip-hist-h);
		background: var(--surface-1);
		overflow: hidden;
	}
	.hist-col {
		position: absolute;
		top: 0;
		bottom: 0;
		width: var(--strip-thumb-w);
		transform: translateX(var(--strip-thumb-center));
		display: flex;
		flex-direction: row;
		align-items: flex-end;
		justify-content: space-between;
		gap: 1px;
		padding: 2px 4px;
		box-sizing: border-box;
	}
	.hist-bar {
		display: block;
		flex: 1 1 0;
		min-height: 1px;
		opacity: var(--opacity-soft);
		border-radius: 0;
		box-shadow: inset 0 0 0 1px rgba(0, 0, 0, 0.4);
		transition: opacity var(--motion-snap) var(--ease-out);
	}
	.hist-bar.full {
		opacity: 1;
		box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.55);
	}
</style>
