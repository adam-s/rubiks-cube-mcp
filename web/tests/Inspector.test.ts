import { describe, it, expect, afterEach, vi, beforeEach } from "vitest";
import { render, cleanup } from "@testing-library/svelte";

afterEach(() => cleanup());

import Inspector from "$lib/components/inspector/Inspector.svelte";
import { ui } from "$lib/stores/ui.svelte";
import { eventKey } from "$lib/events";

beforeEach(() => {
	// Stub fetch so RunInspector doesn't blow up when it asks for a summary.
	vi.stubGlobal(
		"fetch",
		vi.fn().mockResolvedValue({
			ok: true,
			json: async () => ({
				run_id: "run-1",
				workspace: "default",
				session_id: "sess-1",
				status: "solved",
				is_solved: true,
				final_facelet: null,
				turns: 5,
				tokens_in: 100,
				tokens_out: 50,
				cost_usd: 0.001,
				tool_call_count: 3,
				tool_call_errors: 0,
				started_ns: Date.now() * 1e6,
				ended_ns: null,
				duration_ms: null,
				model: "gpt-4o-mini",
				provider: "openai",
			}),
		})
	);
});

describe("Inspector", () => {
	it("renders empty state when nothing is focused", () => {
		ui.focused = null;
		const { getByTestId } = render(Inspector, { props: { events: [] } });
		expect(getByTestId("inspector-empty")).toBeTruthy();
	});

	it("renders RunInspector when ui.focused.kind === 'run'", () => {
		ui.focused = { kind: "run", id: "run-1", workspace: "default", session_id: "sess-1" };
		const { getByTestId } = render(Inspector, { props: { events: [] } });
		expect(getByTestId("run-inspector")).toBeTruthy();
	});

	it("renders EventInspector when ui.focused.kind === 'event'", () => {
		const ev = {
			ts_ns: 1234567,
			kind: "tool_call",
			tool: "apply_moves",
			args: { moves: "R U R'" },
			run_id: "run-1",
		};
		const key = eventKey(ev);
		ui.focused = { kind: "event", id: key };
		const { getByTestId } = render(Inspector, { props: { events: [ev] } });
		expect(getByTestId("event-inspector")).toBeTruthy();
	});
});
