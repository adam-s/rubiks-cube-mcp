import { describe, it, expect, afterEach, beforeEach, vi } from "vitest";
import { render, fireEvent, cleanup, waitFor } from "@testing-library/svelte";

import RunInspector from "$lib/components/inspector/RunInspector.svelte";
import { ui } from "$lib/stores/ui.svelte";

afterEach(() => {
	cleanup();
	vi.unstubAllGlobals();
	ui.launchPrefill = null;
	ui.launchDialogOpen = false;
	ui.activeRuns = new Map();
});

beforeEach(() => {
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
				// allow notes endpoint to also resolve to JSON
				comments: [],
				tags: [],
				label: "",
				score: null,
				updated_ns: 0,
			}),
		})
	);
});

describe("RunInspector verbs", () => {
	it("renders Re-run, Sweep, Copy id, Open JSONL — and no Cancel when not live", async () => {
		const { findByTestId, queryByTestId } = render(RunInspector, {
			props: { run_id: "run-1", workspace: "default", session_id: "sess-1" },
		});
		await findByTestId("run-act-rerun");
		expect(queryByTestId("run-act-sweep")).toBeTruthy();
		expect(queryByTestId("run-act-copy")).toBeTruthy();
		expect(queryByTestId("run-act-jsonl")).toBeTruthy();
		expect(queryByTestId("run-act-cancel")).toBeNull();
	});

	it("Re-run opens the LauncherDialog in single mode", async () => {
		const { findByTestId } = render(RunInspector, {
			props: { run_id: "run-1", workspace: "default", session_id: "sess-1" },
		});
		const btn = await findByTestId("run-act-rerun");
		await fireEvent.click(btn);
		expect(ui.launchDialogOpen).toBe(true);
		expect(ui.launchPrefill?.mode).toBe("single");
	});

	it("Sweep opens the LauncherDialog in sweep mode", async () => {
		const { findByTestId } = render(RunInspector, {
			props: { run_id: "run-1", workspace: "default", session_id: "sess-1" },
		});
		const btn = await findByTestId("run-act-sweep");
		await fireEvent.click(btn);
		expect(ui.launchDialogOpen).toBe(true);
		expect(ui.launchPrefill?.mode).toBe("sweep");
	});

	it("Cancel verb appears only when the focused run is in ui.activeRuns", async () => {
		ui.activeRuns = new Map([
			[
				"run-1",
				{
					run_id: "run-1",
					workspace: "default",
					session_id: "sess-1",
					kind: "solver",
					started_ns: Date.now() * 1e6,
					parent_run_id: null,
					sweep_id: null,
					meta: {},
				},
			],
		]);
		const { findByTestId } = render(RunInspector, {
			props: { run_id: "run-1", workspace: "default", session_id: "sess-1" },
		});
		await waitFor(() => findByTestId("run-act-cancel"));
	});
});
