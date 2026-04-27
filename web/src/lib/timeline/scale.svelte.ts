// Shared time-scale state. Linear map from ns domain to px range.
// Read by TimeStrip + TraceTree active-row + CubeNet currentT binding.

import type { RunEvent } from "$lib/api";

export const timeline = $state({
	// `domain` is the run's full time extent (with 5% padding) — it does NOT
	// change when the user zooms. Set once per run by setDomainFromEvents.
	domain: [0, 0] as [number, number],
	// `range` is the content-pixel extent. `naturalWidth` in TimeStrip drives
	// it and grows with `zoomFactor`, so 2× zoom doubles the content width
	// and the browser's native scrollbar handle naturally halves.
	range: [0, 0] as [number, number],
	// 1 = whole run fits the viewport. 2× = content is twice as wide and
	// scrolls. Mutated by `setZoom` (wheel handler in TimeStrip).
	zoomFactor: 1 as number,
	workspace: null as [number, number] | null,
});

export const MIN_ZOOM = 1;
export const MAX_ZOOM = 50;

export function px(ns: number): number {
	const [d0, d1] = timeline.domain;
	const [r0, r1] = timeline.range;
	if (d1 === d0) return r0;
	return r0 + ((ns - d0) / (d1 - d0)) * (r1 - r0);
}

export function ns(pixel: number): number {
	const [d0, d1] = timeline.domain;
	const [r0, r1] = timeline.range;
	if (r1 === r0) return d0;
	return d0 + ((pixel - r0) / (r1 - r0)) * (d1 - d0);
}

export function setDomainFromEvents(events: RunEvent[]): void {
	if (events.length === 0) {
		timeline.domain = [0, 0];
		return;
	}
	let lo = events[0].ts_ns;
	let hi = events[0].ts_ns;
	for (const e of events) {
		const t = e.ts_ns;
		if (t < lo) lo = t;
		if (t > hi) hi = t;
		const end = (e as { ts_end_ns?: number }).ts_end_ns;
		if (typeof end === "number" && end > hi) hi = end;
	}
	const span = Math.max(1, hi - lo);
	const pad = span * 0.05;
	timeline.domain = [lo - pad, hi + pad];
	// Reset zoom whenever the run changes — otherwise switching runs
	// inherits the previous run's zoom, which is rarely what the user wants.
	timeline.zoomFactor = 1;
}

export function setRange(r0: number, r1: number): void {
	timeline.range = [r0, r1];
}

// Set domain directly. Clamps to a sane minimum span so wheel-zoom can't
// collapse the axis to a point. Callers that need to anchor zoom around
// a cursor x-position should compute the new (d0, d1) pair themselves and
// pass it in — see `zoomAround` below.
export function setDomain(d0: number, d1: number): void {
	const MIN_SPAN_NS = 1_000_000; // 1 ms — below this, ticks degenerate.
	if (d1 - d0 < MIN_SPAN_NS) {
		const mid = (d0 + d1) / 2;
		d0 = mid - MIN_SPAN_NS / 2;
		d1 = mid + MIN_SPAN_NS / 2;
	}
	timeline.domain = [d0, d1];
}

// Playback advance per tick. Pure function so it's testable in isolation
// and the call site can't accidentally pass the visible domain span — the
// parameter name is `runSpanNs`, and that IS the contract: 1× means the
// run plays back over `basePlaybackMs` of wall time, regardless of zoom.
// Bug history: when this read `timeline.domain[1] - timeline.domain[0]`
// directly, zooming in via the wheel narrowed the domain and the
// advance-per-tick collapsed too — so the playhead crawled through fewer
// run-ns per second of wall time, even though the speed selector still
// showed "1×". The user reported it as "the replay is not on the same
// scale in time."
export function playbackAdvanceNs(
	runSpanNs: number,
	dtMs: number,
	speed: number,
	basePlaybackMs = 6000,
): number {
	return (Math.max(1, runSpanNs) / basePlaybackMs) * dtMs * speed;
}

// Wheel-zoom anchored at the time under the cursor. The ts under the
// cursor stays under the cursor; everything else slides.
//
//   factor < 1  → zoom in  (content gets wider, scrollbar handle shrinks)
//   factor > 1  → zoom out (content gets narrower, handle grows)
//
// What this does:
//   1. Read the time at the cursor's content-x BEFORE the zoom mutates state.
//   2. Update timeline.zoomFactor (clamped to [MIN_ZOOM, MAX_ZOOM]).
//   3. Compute the new content-x of that anchor under the new zoom + return
//      it so the caller can set scrollEl.scrollLeft accordingly. We can't
//      adjust the scroll here because timeline.range still holds the OLD
//      content width — TimeStrip's $effect on naturalWidth syncs it in a
//      microtask. Returning the target lets the caller use the new value
//      directly without waiting on reactivity.
//
// History: this used to mutate `timeline.domain` (narrow the visible time
// range), which made the per-pixel time-density change with zoom AND meant
// the scrollbar handle never reacted to zoom (content width was constant).
// The new model — `domain` stable at run extent, `zoomFactor` scales the
// content — fixes both.
export function zoomAround(
	pixelAnchorContent: number,
	factor: number,
	baseWidth: number,
): { newScrollContentX: number; zoomChanged: boolean } {
	const oldZoom = timeline.zoomFactor;
	const targetZoom = oldZoom / factor;
	const newZoom = Math.max(MIN_ZOOM, Math.min(MAX_ZOOM, targetZoom));
	if (newZoom === oldZoom) {
		return { newScrollContentX: pixelAnchorContent, zoomChanged: false };
	}
	const [d0, d1] = timeline.domain;
	const span = Math.max(1, d1 - d0);
	const anchorTs = ns(pixelAnchorContent);
	timeline.zoomFactor = newZoom;
	// The $effect in TimeStrip will sync timeline.range[1] to
	// `baseWidth * newZoom` after this turn. Compute the new content-x of
	// the anchor manually using the same formula so the caller can scroll
	// without waiting on reactivity.
	const newNaturalWidth = baseWidth * newZoom;
	const newScrollContentX = ((anchorTs - d0) / span) * newNaturalWidth;
	return { newScrollContentX, zoomChanged: true };
}
