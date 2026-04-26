import { describe, it, expect, beforeEach } from "vitest";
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
