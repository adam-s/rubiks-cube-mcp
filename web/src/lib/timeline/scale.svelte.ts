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
