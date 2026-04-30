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
	it("groups every run sharing a loop_id under a single loop entry, keyed by loop_id not by orchestrator run", () => {
		// pre-fix (the second fix in this thread): the parent row was a
		// specific orchestrator run; a multi-iteration loop has multiple
		// orchestrators, but `Map.set(loop_id, orch)` kept only the last
		// and silently dropped the others from the sidebar. The post-fix
		// shape carries `loop_id` + `runs[]` (every run in chronological
		// order) so the parent UI is synthesized from loop metadata, not
		// picked from any single run.
		const items: RecentRun[] = [
			mkRun("orch1a", { loop_id: "L1", kind: "orchestrator" }),
			mkRun("solver1a", { loop_id: "L1", kind: "solver" }),
			mkRun("orch1b", { loop_id: "L1", kind: "orchestrator" }),
			mkRun("solver1b", { loop_id: "L1", kind: "solver" }),
			mkRun("solo"),
			mkRun("orch2", { loop_id: "L2", kind: "orchestrator" }),
		];
		const out = groupByLoop(items);
		expect(out).toHaveLength(3);
		expect(out[0].kind).toBe("loop");
		if (out[0].kind === "loop") {
			expect(out[0].loop_id).toBe("L1");
			// Every run with loop_id=L1 must be in the group — the bug
			// was `orch1b` silently overwriting `orch1a`. Both must
			// appear, plus both solvers, in chronological order.
			expect(out[0].runs.map((r) => r.run_id)).toEqual([
				"orch1a", "solver1a", "orch1b", "solver1b",
			]);
		}
		expect(out[1].kind).toBe("solo");
		if (out[1].kind === "solo") expect(out[1].run.run_id).toBe("solo");
		expect(out[2].kind).toBe("loop");
		if (out[2].kind === "loop") {
			expect(out[2].loop_id).toBe("L2");
			expect(out[2].runs.map((r) => r.run_id)).toEqual(["orch2"]);
		}
	});

	it("a loop with solvers but no orchestrator still groups as a loop (not surfaced as solos)", () => {
		// Pre-second-fix special case: when no orchestrator was visible
		// the implementation surfaced solvers as solos. That decision
		// was tied to the orchestrator-as-parent design; now the loop
		// itself is the parent (synthesized from loop_id), so a
		// solver-only group is a normal loop group with iterations=0.
		const items: RecentRun[] = [
			mkRun("solver1a", { loop_id: "L1", kind: "solver" }),
			mkRun("solver1b", { loop_id: "L1", kind: "solver" }),
		];
		const out = groupByLoop(items);
		expect(out).toHaveLength(1);
		expect(out[0].kind).toBe("loop");
		if (out[0].kind === "loop") {
			expect(out[0].loop_id).toBe("L1");
			expect(out[0].runs.map((r) => r.run_id)).toEqual(["solver1a", "solver1b"]);
		}
	});
});

describe("loopRollup", () => {
	it("sums tokens_in/out + cost across every run, derives iterations from orchestrator count", () => {
		// pre-fix: the parent row showed one orchestrator's ~1k tokens
		// even though the loop's solver runs collectively burned 50k+.
		// The rollup makes the synthesized loop header read as the
		// loop's total spend, and iterations is the count of orchestrator
		// runs (one per iteration) — not the count of all runs.
		const runs = [
			mkRun("orch1", {
				loop_id: "L1", kind: "orchestrator",
				tokens_in: 500, tokens_out: 200, cost_usd: 0.001,
			}),
			mkRun("solver1", {
				loop_id: "L1", kind: "solver",
				tokens_in: 5000, tokens_out: 1000, cost_usd: 0.05,
			}),
			mkRun("orch2", {
				loop_id: "L1", kind: "orchestrator",
				tokens_in: 600, tokens_out: 250, cost_usd: 0.0015,
			}),
			mkRun("solver2", {
				loop_id: "L1", kind: "solver",
				tokens_in: 4500, tokens_out: 800, cost_usd: 0.04,
			}),
		];
		const r = loopRollup(runs);
		expect(r.tokensIn).toBe(500 + 5000 + 600 + 4500);
		expect(r.tokensOut).toBe(200 + 1000 + 250 + 800);
		expect(Math.abs(r.cost - (0.001 + 0.05 + 0.0015 + 0.04))).toBeLessThan(1e-9);
		// 2 orchestrators in this group → 2 iterations
		expect(r.iterations).toBe(2);
	});

	it("iterations counts only orchestrator runs, not solvers", () => {
		// Pre-second-fix: `iterations` was `solvers.length` which would
		// equal solvers in flight before their orchestrator landed.
		// Now derived from `kind === "orchestrator"` so a loop with
		// 5 solvers and 1 orch reads as 1 iteration, not 5.
		const runs = [
			mkRun("orch", { loop_id: "L1", kind: "orchestrator" }),
			mkRun("s1", { loop_id: "L1", kind: "solver" }),
			mkRun("s2", { loop_id: "L1", kind: "solver" }),
			mkRun("s3", { loop_id: "L1", kind: "solver" }),
		];
		expect(loopRollup(runs).iterations).toBe(1);
	});
});
