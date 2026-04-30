import { describe, it, expect, beforeEach, afterEach } from "vitest";
import { render, cleanup, waitFor } from "@testing-library/svelte";
import CubePanel from "$lib/components/cube/CubePanel.svelte";
import { ui } from "$lib/stores/ui.svelte";
import { eventKey } from "$lib/events";
import { hammingDistance, SOLVED } from "$lib/cube";

const T0 = 1_000_000_000_000;
// 54 chars; differs from SOLVED in several positions.
const SCRAMBLED =
	"FUUUUUUUU" + "DRRRRRRRR" + "LFFFFFFFF" + "RDDDDDDDD" + "BLLLLLLLL" + "UBBBBBBBB";

const events = [
	{ ts_ns: T0, kind: "run_start", run_id: "r" },
	{ ts_ns: T0 + 1_000_000, kind: "model_response", run_id: "r", turn: 1, text: "", stop_reason: "tool_use", in_tokens: 0, out_tokens: 0, tool_call_count: 1 },
	{ ts_ns: T0 + 2_000_000, kind: "tool_call", run_id: "r", tool: "scramble", args: {}, result_state: SCRAMBLED },
	{ ts_ns: T0 + 3_000_000, kind: "model_response", run_id: "r", turn: 2, text: "", stop_reason: "tool_use", in_tokens: 0, out_tokens: 0, tool_call_count: 1 },
	{ ts_ns: T0 + 4_000_000, kind: "tool_call", run_id: "r", tool: "apply_moves", args: { moves: "U" }, result_state: SOLVED },
	{ ts_ns: T0 + 5_000_000, kind: "run_end", run_id: "r", status: "solved" },
] as const;

beforeEach(() => {
	ui.currentT = null;
	ui.focused = null;
});

function activeKeyAt(t: number): string | null {
	let last: string | null = null;
	for (const e of events) {
		if (e.ts_ns <= t) last = eventKey(e as never);
		else break;
	}
	return last;
}

function faceletAt(t: number): string {
	let last: string | null = null;
	for (const e of events) {
		if (e.ts_ns > t) break;
		if (e.kind === "tool_call" && typeof (e as { result_state?: string }).result_state === "string") {
			last = (e as { result_state: string }).result_state;
		}
	}
	return last ?? SOLVED;
}

describe("scrub semantics", () => {
	it("active row is the latest event with ts_ns <= currentT", () => {
		const t = T0 + 2_500_000;
		expect(activeKeyAt(t)).toBe(eventKey(events[2] as never));
	});

	it("CubeNet facelet at currentT is the latest tool_call.result_state", () => {
		expect(faceletAt(T0 + 500_000)).toBe(SOLVED); // before any tool_call
		expect(faceletAt(T0 + 2_500_000)).toBe(SCRAMBLED);
		expect(faceletAt(T0 + 4_500_000)).toBe(SOLVED);
	});

	it("hammingDistance follows the scrub", () => {
		expect(hammingDistance(faceletAt(T0 + 500_000))).toBe(0);
		expect(hammingDistance(faceletAt(T0 + 2_500_000))).toBeGreaterThan(0);
		expect(hammingDistance(faceletAt(T0 + 4_500_000))).toBe(0);
	});
});

// Live reactivity test: pure-function scrub semantics above can pass while
// the actual `$derived.by` graph in CubePanel is broken. Mount the real
// component, drive ui.currentT, and verify the rendered status badge
// (which reads from the same derivation as the cube view) updates.
describe("CubePanel scrub reactivity", () => {
	afterEach(() => {
		cleanup();
		ui.currentT = null;
		ui.replayMode = false;
		ui.playing = false;
		ui.cubeAnimating = false;
	});

	// Same fixture as above, minus the run_end event — the status badge
	// pins to run_end's status when present and would mask the reactive
	// signal we're trying to observe.
	const liveEvents = [
		{ ts_ns: T0, kind: "run_start", run_id: "r" },
		{
			ts_ns: T0 + 2_000_000,
			kind: "tool_call",
			run_id: "r",
			tool: "scramble",
			args: {},
			result_state: SCRAMBLED,
		},
		{
			ts_ns: T0 + 4_000_000,
			kind: "tool_call",
			run_id: "r",
			tool: "apply_moves",
			args: { moves: "U", facelet: SCRAMBLED },
			result_state: SOLVED,
		},
	];

	it("status badge tracks ui.currentT moving across tool_call boundaries", async () => {
		// Park before any tool_call so initial render shows the SOLVED default.
		ui.currentT = T0 - 1_000_000;
		const { getByTestId } = render(CubePanel, { props: { events: liveEvents } });

		// Before any tool_call: facelet defaults to SOLVED → "solved".
		await waitFor(() => {
			expect(getByTestId("cube-status").textContent?.trim()).toBe("solved");
		});

		// After scramble tool_call: facelet === SCRAMBLED → "scrambled".
		ui.currentT = T0 + 2_500_000;
		await waitFor(() => {
			expect(getByTestId("cube-status").textContent?.trim()).toBe("scrambled");
		});

		// After apply_moves restores SOLVED: back to "solved".
		ui.currentT = T0 + 4_500_000;
		await waitFor(() => {
			expect(getByTestId("cube-status").textContent?.trim()).toBe("solved");
		});

		// Backward scrub must also re-derive — regression on $derived.by
		// invalidation would leave the badge stuck on the last-seen value.
		ui.currentT = T0 + 2_500_000;
		await waitFor(() => {
			expect(getByTestId("cube-status").textContent?.trim()).toBe("scrambled");
		});
	});
});
