import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, fireEvent, cleanup, waitFor } from "@testing-library/svelte";

import IterationsTab from "$lib/components/prompts/IterationsTab.svelte";
import { ui } from "$lib/stores/ui.svelte";
import type { EvolutionLoop, RecentRun } from "$lib/api";

const WORKSPACE = "ws-test";
const PROMPT_ID = "prompt-A";
const OTHER_PROMPT_ID = "prompt-B";

function loop(id: string, target_prompt_id: string, opts: Partial<EvolutionLoop> = {}): EvolutionLoop {
	return {
		id,
		workspace: WORKSPACE,
		target_prompt_id,
		orchestrator_agent_id: "orch-1",
		solver_agent_id: "solver-1",
		iteration_budget: 5,
		cost_budget_usd: 1.0,
		session_id: `sess-${id}`,
		status: "done",
		score_target: null,
		cost_used_usd: 0.1,
		tokens_in_total: 0,
		tokens_out_total: 0,
		iterations: [
			{
				index: 0,
				version_id: "ver-1",
				run_id: "solver-run-1",
				orchestrator_run_id: "orch-run-1",
				score: 0.5,
				is_solved: true,
				cost_usd: 0.05,
				orchestrator_cost_usd: 0.05,
				tokens_in: 0,
				tokens_out: 0,
				turns: 1,
				started_ns: 1,
				ended_ns: 2,
			},
		],
		started_ns: 1,
		stopped_ns: 2,
		failure_reason: null,
		stop_reason: null,
		consecutive_failures: 0,
		...opts,
	};
}

const RECENT_RUNS: RecentRun[] = [
	{
		run_id: "solver-run-1",
		session_id: "sess-loop-A",
		workspace: WORKSPACE,
		started_ns: 0,
		status: "solved",
	} as RecentRun,
];

beforeEach(() => {
	ui.selectedWorkspaceId = WORKSPACE;
	ui.focused = null;
	ui.compareBaseId = null;
	ui.vdTab = "body";
});

afterEach(() => {
	cleanup();
	vi.unstubAllGlobals();
});

function setupFetch(loops: EvolutionLoop[]) {
	vi.stubGlobal(
		"fetch",
		vi.fn(async (url: string) => {
			const u = String(url);
			if (u.endsWith(`/api/workspaces/${WORKSPACE}/loops`)) {
				return { ok: true, json: async () => loops } as unknown as Response;
			}
			return { ok: false, status: 404, text: async () => `unhandled: ${u}` } as unknown as Response;
		}),
	);
}

describe("IterationsTab", () => {
	it("renders only loops whose target_prompt_id matches the focused prompt", async () => {
		setupFetch([loop("loop-A", PROMPT_ID), loop("loop-B", OTHER_PROMPT_ID)]);
		const { queryByTestId, findByTestId } = render(IterationsTab, {
			props: { promptId: PROMPT_ID, recentRuns: RECENT_RUNS },
		});

		await findByTestId("iterations-loop-loop-A");
		// Loop targeting a different prompt must NOT render.
		expect(queryByTestId("iterations-loop-loop-B")).toBeNull();
	});

	it("clicking an iteration's solver-run link sets ui.focused to that run", async () => {
		setupFetch([loop("loop-A", PROMPT_ID)]);
		const { findByTestId } = render(IterationsTab, {
			props: { promptId: PROMPT_ID, recentRuns: RECENT_RUNS },
		});

		const block = await findByTestId("iterations-loop-loop-A");
		// Buttons render in row order: [orch, solver, diff]. The solver
		// button's text is `…{run_id.slice(-8)}` → `…er-run-1` for our
		// fixture's "solver-run-1". Diff is text === "diff". Match by
		// excluding diff and taking the second remaining (solver).
		const linkButtons = Array.from(
			block.querySelectorAll<HTMLButtonElement>("button.link"),
		);
		const runButtons = linkButtons.filter(
			(b) => b.textContent?.trim() !== "diff",
		);
		// [orch, solver]
		expect(runButtons.length).toBe(2);
		const solverBtn = runButtons[1];
		await fireEvent.click(solverBtn);

		await waitFor(() => {
			expect(ui.focused).toMatchObject({ kind: "run", id: "solver-run-1" });
		});
	});

	it("clicking the diff button sets ui.compareBaseId and switches vdTab to diff", async () => {
		setupFetch([loop("loop-A", PROMPT_ID)]);
		const { findByTestId } = render(IterationsTab, {
			props: { promptId: PROMPT_ID, recentRuns: RECENT_RUNS },
		});

		const block = await findByTestId("iterations-loop-loop-A");
		const buttons = Array.from(block.querySelectorAll<HTMLButtonElement>("button.link"));
		const diffBtn = buttons.find((b) => b.textContent?.trim() === "diff");
		expect(diffBtn).toBeTruthy();
		await fireEvent.click(diffBtn!);

		await waitFor(() => {
			expect(ui.compareBaseId).toBe("ver-1");
			expect(ui.vdTab).toBe("diff");
		});
	});
});
