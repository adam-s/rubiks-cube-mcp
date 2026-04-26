import { describe, it, expect, beforeEach } from "vitest";
import { timeline, px, ns, setDomainFromEvents, setRange } from "$lib/timeline/scale.svelte";
import { ui } from "$lib/stores/ui.svelte";

beforeEach(() => {
	ui.currentT = null;
	ui.playing = false;
	timeline.domain = [0, 0];
	timeline.range = [0, 0];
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
