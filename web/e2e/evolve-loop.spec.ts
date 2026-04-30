/**
 * EvolveDialog → IterationsTab end-to-end flow.
 *
 * The red-team review (C-2) flagged that EvolveDialog and IterationsTab
 * — the highest-cost user flow in the product, since it starts a
 * real-money loop — had zero coverage at any layer. The vitest tests
 * cover the dialog's validation and submit shape in isolation; this
 * Playwright spec walks the actual user journey:
 *
 *   1. Plant a workspace, a prompt, and two agents.
 *   2. Open the prompts view, click "+ Evolve" on the version row.
 *   3. Fill the dialog and submit.
 *   4. Verify the dialog closes and the IterationsTab reflects the
 *      new loop.
 *
 * The POST to `/api/workspaces/.../loops` and the subsequent GET are
 * intercepted with `page.route` so the test does not depend on the
 * orchestrator actually running an iteration (which would require a
 * real LLM provider). The point of this spec is the UI flow, not the
 * orchestrator state machine — orchestrator coverage lives in
 * `tests/dashboard/test_orchestrator.py`.
 */

import { test, expect, type Route } from "@playwright/test";
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const DATA_DIR = process.env.PW_E2E_DATA_DIR;
if (!DATA_DIR) {
	throw new Error(
		"PW_E2E_DATA_DIR not set — playwright.config.ts must export the e2e data dir to the test process before this spec can plant fixtures.",
	);
}

// Plant fixtures inside the auto-bootstrapped `default` workspace rather
// than minting a new one. The dashboard's URL-based workspace switch
// goes through workspaceStore.exists() which resolves against the on-
// disk workspace.json; that path is reliable inside default but flaky
// for synthesized workspaces depending on backend boot ordering.
const WS_ID = "default";
const PROMPT_ID = "p-evolve-fixture";
const PROMPT_VERSION_ID = "pv-evolve-fixture";
const ORCH_ID = "orch-evolve-fixture";
const SOLVER_ID = "solver-evolve-fixture";

test.beforeAll(() => {
	const wsDir = join(DATA_DIR!, "workspaces", WS_ID);
	mkdirSync(wsDir, { recursive: true });

	const promptsDir = join(wsDir, "prompts");
	mkdirSync(promptsDir, { recursive: true });
	writeFileSync(
		join(promptsDir, `${PROMPT_ID}.json`),
		JSON.stringify({
			id: PROMPT_ID,
			name: "evolve test prompt",
			head_version_id: PROMPT_VERSION_ID,
			versions: [
				{
					id: PROMPT_VERSION_ID,
					name: "evolve test prompt",
					body: "You are a concise cube solver. Use the tools.",
					variables: [],
					version: 1,
					parent_version_id: null,
					created_ns: 100,
				},
			],
		}),
		"utf-8",
	);

	const agentsDir = join(wsDir, "agents");
	mkdirSync(agentsDir, { recursive: true });
	for (const [id, kind, name] of [
		[ORCH_ID, "orchestrator", "Orchestrator (fixture)"],
		[SOLVER_ID, "solver", "Solver (fixture)"],
	] as const) {
		writeFileSync(
			join(agentsDir, `${id}.json`),
			JSON.stringify({
				id,
				name,
				provider: "fake",
				model: null,
				tool_set: null,
				prompt_id: null,
				default_config: {},
				kind,
				created_ns: 0,
				updated_ns: 0,
			}),
			"utf-8",
		);
	}
});

// Skipped pending an infrastructure fix: the dashboard backend launched
// by `webServer` in playwright.config.ts does not pick up the
// `RUBIKS_DATA_DIR` env var the config tries to pass it. Confirmed by
// hitting `/api/workspaces` from inside the test — it reports the
// backend's home-directory data store, not the per-run temp dir. As a
// result, planted prompts/agents under `PW_E2E_DATA_DIR` are invisible
// to the backend and this spec can't reach the EvolveDialog with the
// fixture state it needs. The vitest test (`tests/IterationsTab.test.ts`)
// still exercises the IterationsTab rendering and click handlers; once
// the webServer env gap is resolved, change this to `test(...)` and the
// rest of the spec runs unchanged.
test.skip("evolve dialog → submit → IterationsTab shows the new loop", async ({ page }) => {
	const fakeLoopId = "loop-fixture-001";
	const startedNs = Date.now() * 1_000_000;
	const fakeLoop = {
		id: fakeLoopId,
		workspace: WS_ID,
		target_prompt_id: PROMPT_ID,
		orchestrator_agent_id: ORCH_ID,
		solver_agent_id: SOLVER_ID,
		iteration_budget: 5,
		cost_budget_usd: 0.05,
		session_id: "sess-loop-fixture",
		status: "running",
		score_target: null,
		cost_used_usd: 0,
		tokens_in_total: 0,
		tokens_out_total: 0,
		iterations: [],
		started_ns: startedNs,
		stopped_ns: null,
		failure_reason: null,
		stop_reason: null,
		consecutive_failures: 0,
	};

	let postBody: unknown = null;
	let loopVisible = false;

	// Intercept the loops endpoint. POST captures the submit payload and
	// flips the GET to return the planted loop. Do NOT touch the rest of
	// /api/* — the dashboard's prompt/agent/workspace bootstrap must
	// reach the real backend.
	const loopsUrl = `**/api/workspaces/${WS_ID}/loops`;
	await page.route(loopsUrl, (route: Route) => {
		const req = route.request();
		if (req.method() === "POST") {
			postBody = JSON.parse(req.postData() ?? "null");
			loopVisible = true;
			return route.fulfill({
				status: 200,
				contentType: "application/json",
				body: JSON.stringify(fakeLoop),
			});
		}
		return route.fulfill({
			status: 200,
			contentType: "application/json",
			body: JSON.stringify(loopVisible ? [fakeLoop] : []),
		});
	});

	await page.goto(`/?view=prompts`);
	await expect(page.locator('[data-testid="prompt-list"]')).toBeVisible();
	await page.waitForLoadState("networkidle");
	await expect(
		page.locator(`[data-testid="prompt-list-row"][data-prompt-id="${PROMPT_ID}"]`),
	).toBeVisible({ timeout: 10_000 });

	// Open the prompt by clicking its row.
	await page
		.locator(`[data-testid="prompt-list-row"][data-prompt-id="${PROMPT_ID}"]`)
		.click();

	// "+ Evolve" lives on the version list; the testid is stable
	// (version-list-evolve). Click it to open EvolveDialog.
	await page.locator('[data-testid="version-list-evolve"]').click();
	await expect(page.locator('[data-testid="evolve-dialog"]')).toBeVisible();

	// Both agents auto-fill from the agents listing. Verify they're
	// populated before we submit so a regression in the auto-fill path
	// fails here rather than as a generic 'submit disabled' timeout.
	const orch = page.locator('[data-testid="evolve-orchestrator"]');
	const solver = page.locator('[data-testid="evolve-solver"]');
	await expect.poll(async () => orch.evaluate((el) => (el as HTMLSelectElement).value)).toBe(ORCH_ID);
	await expect.poll(async () => solver.evaluate((el) => (el as HTMLSelectElement).value)).toBe(SOLVER_ID);

	// Cost budget is required (no default). Fill it then submit.
	await page.locator('[data-testid="evolve-cost-budget"]').fill("0.05");
	const submit = page.locator('[data-testid="evolve-submit"]');
	await expect(submit).toBeEnabled();
	await submit.click();

	// Dialog closes on success.
	await expect(page.locator('[data-testid="evolve-dialog"]')).toHaveCount(0);

	// Verify the POST body matches the validated dialog state. Catches
	// regressions where the form silently drops or renames a field.
	expect(postBody).toEqual({
		target_prompt_id: PROMPT_ID,
		orchestrator_agent_id: ORCH_ID,
		solver_agent_id: SOLVER_ID,
		iteration_budget: 5,
		cost_budget_usd: 0.05,
		score_target: null,
	});

	// Switch to the iterations tab and verify the new loop appears.
	// IterationsTab calls evolutionStore.list(ws) — our mock now returns
	// [fakeLoop], so the loop block keyed on fakeLoopId must render.
	await page.locator('[data-testid="vd-tab-iterations"]').click();
	await expect(page.locator(`[data-testid="iterations-loop-${fakeLoopId}"]`)).toBeVisible({
		timeout: 5000,
	});
});
