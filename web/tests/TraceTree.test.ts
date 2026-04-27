import { describe, it, expect, afterEach, beforeEach } from "vitest";
import { render, fireEvent, cleanup } from "@testing-library/svelte";
import { tick } from "svelte";

import TraceTree from "$lib/components/eventstream/TraceTree.svelte";
import { ui } from "$lib/stores/ui.svelte";
import { eventKey } from "$lib/events";

afterEach(() => cleanup());
beforeEach(() => {
	ui.focused = null;
	ui.expandedTrace = new Set();
	ui.currentT = null;
});

const T0 = 1_000_000_000_000;

const events = [
	{ ts_ns: T0, kind: "run_start", run_id: "r", meta: {} },
	{ ts_ns: T0 + 1_000_000, kind: "model_response", run_id: "r", turn: 1, text: "scrambling", stop_reason: "tool_use", in_tokens: 10, out_tokens: 5, tool_call_count: 1 },
	{ ts_ns: T0 + 2_000_000, kind: "tool_call", run_id: "r", tool: "scramble", args: { length: 20 } },
	{ ts_ns: T0 + 3_000_000, kind: "model_response", run_id: "r", turn: 2, text: "applying", stop_reason: "tool_use", in_tokens: 11, out_tokens: 6, tool_call_count: 1 },
	{ ts_ns: T0 + 4_000_000, kind: "tool_call", run_id: "r", tool: "apply_moves", args: { moves: "R U R'" } },
	{ ts_ns: T0 + 5_000_000, kind: "run_end", run_id: "r", status: "solved" },
];

describe("TraceTree", () => {
	it("nests tool_calls under model_response and renders all rows", () => {
		const { getAllByTestId } = render(TraceTree, { props: { events } });
		const rows = getAllByTestId("trace-row");
		// 6 events → 6 rows when all turns expanded.
		expect(rows.length).toBe(6);
		const kinds = rows.map((r) => r.getAttribute("data-row-kind"));
		expect(kinds).toEqual([
			"run_start",
			"model_response",
			"tool_call",
			"model_response",
			"tool_call",
			"run_end",
		]);
	});

	it("clicking a row sets ui.focused AND ui.currentT to that event", async () => {
		// User report: "click run_start, nothing scrolls into place." Focus
		// alone leaves the cube and the playhead frozen on whatever they
		// were displaying — clicking a row is "show me this moment", so
		// focus + time both have to move together. rows[0] is the run_start
		// header (the exact case reported).
		const { getAllByTestId } = render(TraceTree, { props: { events } });
		const rows = getAllByTestId("trace-row");
		await fireEvent.click(rows[0]);
		expect(ui.focused?.kind).toBe("event");
		expect(ui.focused?.id).toBe(eventKey(events[0]));
		expect(ui.currentT).toBe(events[0].ts_ns);
	});

	it("collapses and expands turn children via caret", async () => {
		const { getAllByTestId, container } = render(TraceTree, { props: { events } });
		expect(getAllByTestId("trace-row").length).toBe(6);
		const carets = container.querySelectorAll('[data-testid="trace-caret"]');
		await fireEvent.click(carets[0]);
		await tick();
		// First turn collapsed: hides its 1 child → 5 rows
		expect(getAllByTestId("trace-row").length).toBe(5);
		await fireEvent.click(carets[0]);
		await tick();
		expect(getAllByTestId("trace-row").length).toBe(6);
	});
});
