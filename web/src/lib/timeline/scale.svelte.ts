// Shared time-scale state. Linear map from ns domain to px range.
// Read by TimeStrip + TraceTree active-row + CubeNet currentT binding.

import type { RunEvent } from "$lib/api";

export const timeline = $state({
	domain: [0, 0] as [number, number],
	range: [0, 0] as [number, number],
	workspace: null as [number, number] | null,
});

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

// Wheel-zoom anchored at cursor pixel `pixelAnchor`. The ts under the cursor
// stays put; the visible window grows or shrinks around it.
//
//   factor < 1  → zoom in (visible span shrinks)
//   factor > 1  → zoom out (visible span grows)
//
// `runBounds` is the natural [first_event, last_event] domain of the run.
// The function caps the visible span at the run's full span and slides the
// resulting window so it stays inside the run — preventing zoom-out from
// drifting off-center and clipping the last thumbnail off the right edge.
export function zoomAround(
	pixelAnchor: number,
	factor: number,
	runBounds: [number, number],
): void {
	const [d0, d1] = timeline.domain;
	const span = d1 - d0;
	if (span <= 0) return;
	const [runLo, runHi] = runBounds;
	const runSpan = Math.max(1, runHi - runLo);
	// 5% padding mirrors setDomainFromEvents so the natural full view is
	// the same whether reached by `setDomainFromEvents` or by zooming out.
	const pad = runSpan * 0.05;
	const maxSpan = runSpan + 2 * pad;
	const anchorTs = ns(pixelAnchor);
	const ratio = (anchorTs - d0) / span;
	let newSpan = span * factor;
	if (newSpan > maxSpan) newSpan = maxSpan;
	let newD0 = anchorTs - ratio * newSpan;
	let newD1 = newD0 + newSpan;
	// Slide so the visible window stays inside the run (with pad). If the
	// span equals the run's full span the window pins to [runLo - pad, runHi + pad].
	const lo = runLo - pad;
	const hi = runHi + pad;
	if (newD0 < lo) { newD0 = lo; newD1 = newD0 + newSpan; }
	if (newD1 > hi) { newD1 = hi; newD0 = newD1 - newSpan; }
	setDomain(newD0, newD1);
}
