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

import { test, expect, type Route, type APIRequestContext } from "@playwright/test";

// Plant fixtures via the API rather than via filesystem write so we
// don't depend on PW_E2E_DATA_DIR aligning with what the backend
// actually reads (an issue that previously gated this spec). All POSTs
// hit the same backend the page will hit, so ID strings round-trip.
const WS_ID = "default";
const PROMPT_NAME = "evolve test prompt";
let PROMPT_ID: string;
let PROMPT_VERSION_ID: string;
let ORCH_ID: string;
let SOLVER_ID: string;

async function plant(req: APIRequestContext): Promise<void> {
	const promptRes = await req.post(`/api/workspaces/${WS_ID}/prompts`, {
		data: {
			name: PROMPT_NAME,
			body: "You are a concise cube solver. Use the tools.",
			variables: [],
		},
	});
	if (!promptRes.ok()) throw new Error(`prompt plant failed: ${promptRes.status()} ${await promptRes.text()}`);
	const prompt = await promptRes.json();
	PROMPT_ID = prompt.id;
	PROMPT_VERSION_ID = prompt.head_version_id;

	for (const [kind, name] of [
		["orchestrator", "Orchestrator (fixture)"],
		["solver", "Solver (fixture)"],
	] as const) {
		const agentRes = await req.post(`/api/workspaces/${WS_ID}/agents`, {
			data: {
				name,
				provider: "fake",
				model: null,
				tool_set: null,
				prompt_id: null,
				kind,
				default_config: {},
			},
		});
		if (!agentRes.ok()) throw new Error(`agent plant failed: ${agentRes.status()} ${await agentRes.text()}`);
		const agent = await agentRes.json();
		if (kind === "orchestrator") ORCH_ID = agent.id;
		else SOLVER_ID = agent.id;
	}
}

test.beforeAll(async ({ playwright }) => {
	const req = await playwright.request.newContext({ baseURL: "http://127.0.0.1:8766" });
	try {
		await plant(req);
	} finally {
		await req.dispose();
	}
});

test("evolve dialog → submit → IterationsTab shows the new loop", async ({ page }) => {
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
	// PromptsView splits into target / coach sub-views. The default
	// tab is target, where the planted fixture prompt lives (orphan
	// prompts default to target — see TargetPromptView in api.py).
	await expect(page.locator('[data-testid="target-prompts-list"]')).toBeVisible();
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

	// Both agents auto-fill from the agents listing. The dialog is
	// master-detail now — AgentPicker triggers only render in whichever
	// slot is active. The slot rail summary is always visible and shows
	// "name · model|provider", so assert against the rail rows.
	await expect(page.locator('[data-testid="evolve-slot-coach"]')).toContainText("Orchestrator (fixture)");
	await expect(page.locator('[data-testid="evolve-slot-solver"]')).toContainText("Solver (fixture)");

	// Cost budget lives in the Budget slot pane (master-detail layout).
	// Click the slot to render the pane, then fill the required cost cap.
	await page.locator('[data-testid="evolve-slot-budget"]').click();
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

// Pre-AgentPicker bug: agent creation forced the user out of EvolveDialog
// (the only path was "Open Library to create agents →"). AgentPicker
// added an inline "+ create" row with a 3-field mini-form. This spec
// pins that flow: open the picker → type a fresh name → click the
// create row → fill the form → submit → verify the new agent comes
// back from /agents and ends up auto-selected for the next /loops POST.
test("evolve dialog → AgentPicker inline create selects the new agent", async ({ page }) => {
	const newOrchName = "inline-created-orch";
	let createdOrchId: string | null = null;

	// Don't intercept /api/workspaces/{ws}/agents — we want the real
	// backend to persist the new agent so the dialog's auto-fill picks
	// it up. Capture the id by sniffing the POST response.
	page.on("response", async (res) => {
		if (
			res.url().endsWith(`/api/workspaces/${WS_ID}/agents`) &&
			res.request().method() === "POST"
		) {
			try {
				const body = await res.json();
				if (body && typeof body === "object" && "id" in body && body.name === newOrchName) {
					createdOrchId = body.id as string;
				}
			} catch {
				/* not JSON — ignore */
			}
		}
	});

	// /loops endpoint — same shape as the first test but we just need the
	// POST body, so a stub 200 with a minimal loop is enough.
	let postBody: { orchestrator_agent_id?: string } | null = null;
	await page.route(`**/api/workspaces/${WS_ID}/loops`, (route: Route) => {
		const req = route.request();
		if (req.method() === "POST") {
			postBody = JSON.parse(req.postData() ?? "null");
			return route.fulfill({
				status: 200,
				contentType: "application/json",
				body: JSON.stringify({
					id: "loop-stub",
					workspace: WS_ID,
					target_prompt_id: PROMPT_ID,
					orchestrator_agent_id: postBody?.orchestrator_agent_id ?? "",
					solver_agent_id: SOLVER_ID,
					iteration_budget: 5,
					cost_budget_usd: 0.05,
					session_id: "sess-stub",
					status: "running",
					score_target: null,
					cost_used_usd: 0,
					tokens_in_total: 0,
					tokens_out_total: 0,
					iterations: [],
					started_ns: Date.now() * 1_000_000,
					stopped_ns: null,
					failure_reason: null,
					stop_reason: null,
					consecutive_failures: 0,
				}),
			});
		}
		return route.fulfill({
			status: 200,
			contentType: "application/json",
			body: JSON.stringify([]),
		});
	});

	await page.goto(`/?view=prompts`);
	await page.waitForLoadState("networkidle");
	await page
		.locator(`[data-testid="prompt-list-row"][data-prompt-id="${PROMPT_ID}"]`)
		.click();
	await page.locator('[data-testid="version-list-evolve"]').click();
	await expect(page.locator('[data-testid="evolve-dialog"]')).toBeVisible();

	// Open the orchestrator picker and type a name that doesn't match any
	// existing agent. The "+ create" row should appear.
	await page.locator('[data-testid="evolve-orchestrator"]').click();
	const search = page.locator('[data-testid="evolve-orchestrator-search"]');
	await expect(search).toBeVisible();
	await search.fill(newOrchName);
	const createRow = page.locator('[data-testid="evolve-orchestrator-create"]');
	await expect(createRow).toBeVisible();
	await createRow.click();

	// Mini-form opens. Name pre-fills with the query. Submit triggers a
	// POST to /agents and auto-selects the result.
	await expect(page.locator('[data-testid="evolve-orchestrator-form-name"]')).toHaveValue(newOrchName);
	await page.locator('[data-testid="evolve-orchestrator-form-submit"]').click();

	// Picker closes on success and trigger now shows the new agent.
	await expect(page.locator('[data-testid="evolve-orchestrator-search"]')).toHaveCount(0);
	await expect(page.locator('[data-testid="evolve-orchestrator"]')).toContainText(newOrchName);

	// Submit the loop. The POST must reference the freshly-created agent
	// — pre-AgentPicker, this scenario was unreachable without leaving
	// the dialog. Cost cap lives in the Budget slot pane in the new
	// master-detail layout — switch to it before filling.
	await page.locator('[data-testid="evolve-slot-budget"]').click();
	await page.locator('[data-testid="evolve-cost-budget"]').fill("0.05");
	await page.locator('[data-testid="evolve-submit"]').click();
	await expect(page.locator('[data-testid="evolve-dialog"]')).toHaveCount(0);

	expect(createdOrchId).not.toBeNull();
	expect(postBody?.orchestrator_agent_id).toBe(createdOrchId);
});
