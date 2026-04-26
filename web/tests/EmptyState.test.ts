import { describe, it, expect, afterEach } from "vitest";
import { render, cleanup } from "@testing-library/svelte";

import Inspector from "$lib/components/inspector/Inspector.svelte";
import EventInspector from "$lib/components/inspector/EventInspector.svelte";
import { ui } from "$lib/stores/ui.svelte";

afterEach(() => {
	cleanup();
	ui.focused = null;
	ui.currentT = null;
});

describe("Empty state preserves the room", () => {
	it("Inspector shows a single-line muted hint when nothing is focused", () => {
		ui.focused = null;
		const { getByTestId } = render(Inspector, { props: { events: [] } });
		const empty = getByTestId("inspector-empty");
		expect(empty).toBeTruthy();
		// Hint, not a directive — it lives in the muted colour.
		expect(empty.textContent ?? "").toMatch(/sidebar/i);
	});
});

describe("EventInspector verbs", () => {
	it("Jump to time updates ui.currentT", async () => {
		const ev = {
			ts_ns: 4242,
			kind: "tool_call",
			tool: "apply_moves",
			run_id: "r",
		};
		const { getByTestId } = render(EventInspector, { props: { event: ev } });
		const btn = getByTestId("event-act-jump");
		btn.click();
		expect(ui.currentT).toBe(4242);
	});

	it("Copy facelet only renders when result_state is a 54-char facelet", () => {
		const evNoFacelet = { ts_ns: 1, kind: "tool_call", tool: "apply_moves", run_id: "r" };
		const a = render(EventInspector, { props: { event: evNoFacelet } });
		expect(a.queryByTestId("event-act-copy-facelet")).toBeNull();
		a.unmount();

		const facelet = "U".repeat(9) + "R".repeat(9) + "F".repeat(9) + "D".repeat(9) + "L".repeat(9) + "B".repeat(9);
		const evWithFacelet = { ts_ns: 1, kind: "tool_call", tool: "apply_moves", result_state: facelet, run_id: "r" };
		const b = render(EventInspector, { props: { event: evWithFacelet } });
		expect(b.getByTestId("event-act-copy-facelet")).toBeTruthy();
	});
});
