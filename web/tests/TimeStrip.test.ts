import { describe, it, expect, beforeEach } from "vitest";
import { timeline, px, ns, setDomainFromEvents, setRange, playbackAdvanceNs, zoomAround, MIN_ZOOM, MAX_ZOOM } from "$lib/timeline/scale.svelte";
import { ui } from "$lib/stores/ui.svelte";

beforeEach(() => {
	ui.currentT = null;
	ui.playing = false;
	timeline.domain = [0, 0];
	timeline.range = [0, 0];
	timeline.zoomFactor = 1;
});

const T0 = 1_000_000_000_000;
const events = [
	{ ts_ns: T0, kind: "run_start" },
	{ ts_ns: T0 + 1_000_000_000, kind: "model_response" },
	{ ts_ns: T0 + 2_000_000_000, kind: "tool_call", tool: "scramble" },
	{ ts_ns: T0 + 5_000_000_000, kind: "run_end" },
];

describe("timeline scale", () => {
	it("setDomainFromEvents covers first to last with ~5% padding", () => {
		setDomainFromEvents(events as never);
		const span = timeline.domain[1] - timeline.domain[0];
		expect(span).toBeGreaterThan(5_000_000_000);
		expect(timeline.domain[0]).toBeLessThanOrEqual(T0);
		expect(timeline.domain[1]).toBeGreaterThanOrEqual(T0 + 5_000_000_000);
	});

	it("px and ns are linear inverses", () => {
		setDomainFromEvents(events as never);
		setRange(0, 1000);
		const t = T0 + 2_000_000_000;
		const x = px(t);
		expect(ns(x)).toBeCloseTo(t, -3);
	});

	it("px maps domain start to range start, end to range end", () => {
		setDomainFromEvents(events as never);
		setRange(0, 1000);
		expect(px(timeline.domain[0])).toBeCloseTo(0, 5);
		expect(px(timeline.domain[1])).toBeCloseTo(1000, 5);
	});
});

describe("playbackAdvanceNs", () => {
	const RUN_SPAN_NS = 6_000_000_000; // 6s of run-time
	const dtMs = 16; // one ~60Hz frame

	it("at 1× the run plays back over basePlaybackMs of wall time", () => {
		// Per-frame advance, summed over basePlaybackMs of wall time, should
		// equal the full run span. (Discretized: at dt=16ms over 6000ms we
		// integrate to runSpan ± rounding.)
		const advance = playbackAdvanceNs(RUN_SPAN_NS, dtMs, 1);
		expect(advance).toBeCloseTo((RUN_SPAN_NS / 6000) * dtMs, -3);
	});

	it("speed multiplies the rate linearly", () => {
		const a1 = playbackAdvanceNs(RUN_SPAN_NS, dtMs, 1);
		const a2 = playbackAdvanceNs(RUN_SPAN_NS, dtMs, 2);
		const a05 = playbackAdvanceNs(RUN_SPAN_NS, dtMs, 0.5);
		expect(a2).toBeCloseTo(a1 * 2, -3);
		expect(a05).toBeCloseTo(a1 * 0.5, -3);
	});

	// Regression: the rate must not change when the visible domain changes.
	// User report: "zoom with scroll wheel — the replay is not on the same
	// scale in time, therefore moving faster." Pre-fix, TimeStrip computed
	// advance from `timeline.domain[1] - timeline.domain[0]` (the visible
	// span, mutated by zoom). The signature here forbids that — the call
	// site must pass run span, and zoom can't reach in.
	it("rate is determined by runSpan, independent of timeline.domain", () => {
		// Simulate "zoomed out" — domain spans the whole run.
		timeline.domain = [0, RUN_SPAN_NS];
		const wide = playbackAdvanceNs(RUN_SPAN_NS, dtMs, 1);
		// Simulate "zoomed in" — domain narrowed to a 100-ms window.
		timeline.domain = [0, 100_000_000];
		const narrow = playbackAdvanceNs(RUN_SPAN_NS, dtMs, 1);
		expect(narrow).toBe(wide);
	});

	it("clamps a 0-length run to a non-zero span so playback can still move", () => {
		// Single-event run: runBounds[1] - runBounds[0] = 0. Without the
		// Math.max(1, …) guard the playhead would freeze at the start.
		const advance = playbackAdvanceNs(0, dtMs, 1);
		expect(advance).toBeGreaterThan(0);
	});
});

describe("zoom model", () => {
	// User report: "the scroll bar does not represent the change size of the
	// zoomed in timeline. If there 2x zoom the size of the scroll handle
	// should be 1/2 and the contining element should be 2x". Pre-fix, zoom
	// mutated `timeline.domain` (the visible time range) and left
	// naturalWidth alone — so the scrollbar handle never reacted. The new
	// model: domain stays at the run extent, `zoomFactor` scales the content
	// pixel width.
	const RUN_LO = 1_000_000_000_000;
	const RUN_HI = RUN_LO + 6_000_000_000;
	const events = [
		{ ts_ns: RUN_LO, kind: "run_start" },
		{ ts_ns: RUN_HI, kind: "run_end" },
	];
	const BASE_WIDTH = 1000;

	it("setDomainFromEvents resets zoomFactor to 1", () => {
		timeline.zoomFactor = 5;
		setDomainFromEvents(events as never);
		expect(timeline.zoomFactor).toBe(1);
	});

	it("zoomAround zoom-in (factor < 1) increases zoomFactor", () => {
		setDomainFromEvents(events as never);
		setRange(0, BASE_WIDTH);
		const before = timeline.zoomFactor;
		const { zoomChanged } = zoomAround(BASE_WIDTH / 2, 0.5, BASE_WIDTH);
		expect(zoomChanged).toBe(true);
		expect(timeline.zoomFactor).toBeGreaterThan(before);
	});

	it("zoomAround zoom-out (factor > 1) decreases zoomFactor — and stops at MIN_ZOOM", () => {
		setDomainFromEvents(events as never);
		setRange(0, BASE_WIDTH);
		// At zoomFactor=1 (already MIN_ZOOM), zooming out should be a no-op.
		const { zoomChanged } = zoomAround(BASE_WIDTH / 2, 2, BASE_WIDTH);
		expect(zoomChanged).toBe(false);
		expect(timeline.zoomFactor).toBe(MIN_ZOOM);
	});

	it("zoomFactor is clamped at MAX_ZOOM", () => {
		setDomainFromEvents(events as never);
		setRange(0, BASE_WIDTH);
		// Stack a lot of zoom-in to push past the cap.
		for (let i = 0; i < 50; i++) zoomAround(BASE_WIDTH / 2, 0.5, BASE_WIDTH);
		expect(timeline.zoomFactor).toBeLessThanOrEqual(MAX_ZOOM);
	});

	it("zoom does not change timeline.domain (the run extent stays put)", () => {
		setDomainFromEvents(events as never);
		setRange(0, BASE_WIDTH);
		const domainBefore: [number, number] = [...timeline.domain] as [number, number];
		zoomAround(BASE_WIDTH / 2, 0.5, BASE_WIDTH);
		expect(timeline.domain[0]).toBe(domainBefore[0]);
		expect(timeline.domain[1]).toBe(domainBefore[1]);
	});

	it("after zoom-in, anchor timestamp lands at expected new content-x", () => {
		// Anchor at content midpoint, zoom in 2× (factor 0.5). The timestamp
		// at the midpoint is run-midpoint; the new naturalWidth is 2 ×
		// BASE_WIDTH, so the run-midpoint maps to content-x = naturalWidth/2.
		setDomainFromEvents(events as never);
		setRange(0, BASE_WIDTH);
		const anchorContentX = BASE_WIDTH / 2;
		const { newScrollContentX } = zoomAround(anchorContentX, 0.5, BASE_WIDTH);
		const newWidth = BASE_WIDTH * timeline.zoomFactor;
		expect(newScrollContentX).toBeCloseTo(newWidth / 2, -1);
	});
});
