import { describe, it, expect, afterEach } from "vitest";
import { render, fireEvent, cleanup } from "@testing-library/svelte";

afterEach(() => cleanup());

import RunRow from "$lib/components/sidebar/RunRow.svelte";
import { groupByLoop, loopRollup } from "$lib/components/sidebar/groupRuns";
import type { RecentRun } from "$lib/api";
import { ui } from "$lib/stores/ui.svelte";

// Minimal RecentRun factory — fills the fields the row + grouping
// algorithm read; everything else stays undefined.
function mkRun(
	run_id: string,
	meta: Record<string, unknown> = {},
	overrides: Partial<RecentRun> = {},
): RecentRun {
	return {
		run_id,
		workspace: "default",
		session_id: "sess-1",
		started_ns: Date.now() * 1e6,
		status: "solved",
		is_solved: true,
		final_facelet: null,
		turns: 0,
		tokens_in: 0,
		tokens_out: 0,
		cost_usd: 0,
		tool_call_count: 0,
		tool_call_errors: 0,
		ended_ns: null,
		duration_ms: null,
		model: null,
		provider: null,
		prompt_id: null,
		prompt_version_id: null,
		agent_id: null,
		parent_run_id: null,
		sweep_id: null,
		n_events: 12,
		meta,
		...overrides,
	} as unknown as RecentRun;
}

describe("Sidebar primitives", () => {
	it("clicking a RunRow sets ui.focused to that run", async () => {
		ui.focused = null;
		const run = mkRun("run-1");
		const { getByTestId } = render(RunRow, {
			props: { run, active: false, live: false },
		});
		await fireEvent.click(getByTestId("run-row"));
		expect(ui.focused).toEqual({
			kind: "run",
			id: "run-1",
			session_id: "sess-1",
			workspace: "default",
		});
	});
});

describe("groupByLoop", () => {
	it("a flat run list with mixed loop_ids must group orchestrator + solvers without reordering buckets", () => {
		// pre-fix: orch + 3 solvers rendered as 4 chronological siblings;
		// this asserts the grouping pulls them under one Loop entry while
		// keeping unrelated runs in chronological position.
		const items: RecentRun[] = [
			mkRun("orch1", { loop_id: "L1", kind: "orchestrator" }),
			mkRun("solver1a", { loop_id: "L1", kind: "solver" }),
			mkRun("solver1b", { loop_id: "L1", kind: "solver" }),
			mkRun("solo"),
			mkRun("orch2", { loop_id: "L2", kind: "orchestrator" }),
		];
		const out = groupByLoop(items);
		expect(out).toHaveLength(3);
		expect(out[0].kind).toBe("loop");
		if (out[0].kind === "loop") {
			expect(out[0].orchestrator.run_id).toBe("orch1");
			expect(out[0].solvers.map((r) => r.run_id)).toEqual(["solver1a", "solver1b"]);
		}
		expect(out[1].kind).toBe("solo");
		if (out[1].kind === "solo") expect(out[1].run.run_id).toBe("solo");
		expect(out[2].kind).toBe("loop");
		if (out[2].kind === "loop") {
			expect(out[2].orchestrator.run_id).toBe("orch2");
			expect(out[2].solvers).toEqual([]);
		}
	});

	it("a loop with solvers but no visible orchestrator falls back to surfacing solvers as solos", () => {
		// pre-fix: an orchestrator hidden by the recent-runs limit would
		// have made all its solvers vanish from the list. Surface them
		// instead so the user doesn't lose runs they actually completed.
		const items: RecentRun[] = [
			mkRun("solver1a", { loop_id: "L1", kind: "solver" }),
			mkRun("solver1b", { loop_id: "L1", kind: "solver" }),
		];
		const out = groupByLoop(items);
		expect(out).toHaveLength(2);
		expect(out.every((g) => g.kind === "solo")).toBe(true);
	});
});

describe("loopRollup", () => {
	it("must sum tokens_in/out + cost across orchestrator and solvers", () => {
		// pre-fix: the orchestrator row showed only its own ~1k tokens
		// even though its loop's solver runs collectively burned 50k+.
		// The rollup makes the parent row read as the loop's total spend.
		const orch = mkRun("orch", {
			loop_id: "L1",
			kind: "orchestrator",
			tokens_in: 500,
			tokens_out: 200,
			cost_usd: 0.001,
		});
		const s1 = mkRun("s1", {
			loop_id: "L1",
			kind: "solver",
			tokens_in: 5000,
			tokens_out: 1000,
			cost_usd: 0.05,
		});
		const s2 = mkRun("s2", {
			loop_id: "L1",
			kind: "solver",
			tokens_in: 4500,
			tokens_out: 800,
			cost_usd: 0.04,
		});
		const r = loopRollup(orch, [s1, s2]);
		expect(r.tokensIn).toBe(500 + 5000 + 4500);
		expect(r.tokensOut).toBe(200 + 1000 + 800);
		// Floats — assert close-enough rather than equal.
		expect(Math.abs(r.cost - (0.001 + 0.05 + 0.04))).toBeLessThan(1e-9);
		// Turns rolls up as iteration count = number of solvers.
		expect(r.turns).toBe(2);
	});
});
