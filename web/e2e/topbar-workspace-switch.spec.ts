/**
 * Workspace switch with a focused run — covers the cascading clear that
 * `ui.selectedWorkspaceId` setter triggers (selectedSessionId,
 * selectedRunId, selectedEventId, focused, active{Prompt,Agent}*).
 *
 * The create-and-switch path is already pinned by
 * topbar-new-workspace.spec.ts. This spec covers the simpler
 * "click another existing workspace in the menu" path, which is the
 * common case and the one most likely to regress if the menu's
 * onclick handler stops going through the cascading setter.
 *
 * Pre-fix shape we want to catch: a regression that wires the menu's
 * onclick to bypass the setter (assigning the raw `_selectedWorkspaceId`
 * field directly, or persisting via `localStorage.setItem` without
 * going through ui) would leave focus stale and the inspector would
 * 404-storm under the new workspace's id.
 */

import { test, expect, type APIRequestContext } from "@playwright/test";

const WS_A = "default";
const WS_B = `e2e-switch-target-${Date.now().toString(36)}`;

async function ensureWorkspace(api: APIRequestContext, id: string): Promise<void> {
	const r = await api.get(`/api/workspaces/${id}`);
	if (r.status() === 200) return;
	const create = await api.post("/api/workspaces", { data: { id, name: id } });
	expect(create.status(), await create.text()).toBe(200);
}

async function launchFakeRun(api: APIRequestContext, ws: string): Promise<{ session_id: string; run_id: string }> {
	const r = await api.post(`/api/workspaces/${ws}/runs`, {
		data: { provider: "fake", fake_scenario: "perfect", fake_seed: 200 },
	});
	expect(r.status(), await r.text()).toBe(200);
	const body = (await r.json()) as Array<{ session_id: string; run_id: string }>;
	return body[0];
}

async function waitForRunDrained(api: APIRequestContext, runId: string, timeoutMs = 10_000): Promise<void> {
	const deadline = Date.now() + timeoutMs;
	while (Date.now() < deadline) {
		const r = await api.get("/api/runs/active");
		const active = (await r.json()) as Array<{ run_id: string }>;
		if (!active.some((h) => h.run_id === runId)) return;
		await new Promise((r) => setTimeout(r, 50));
	}
	throw new Error(`run ${runId} did not drain within ${timeoutMs}ms`);
}

test("switching to another existing workspace clears the focused run and does not 404", async ({ page, request }) => {
	await ensureWorkspace(request, WS_B);
	const { session_id, run_id } = await launchFakeRun(request, WS_A);
	await waitForRunDrained(request, run_id);

	await page.goto(`/?workspace=${WS_A}&session=${session_id}&run=${run_id}`);
	await page.locator(`[data-testid="run-row"][data-run-id="${run_id}"]`).click();
	await expect(page.locator('[data-testid="timestrip"]')).toBeVisible();

	// Watch for stale-workspace 404s on the focused run's path. None
	// must appear after the switch.
	const fourOhFours: string[] = [];
	page.on("response", (resp) => {
		if (resp.status() === 404 && /\/api\/workspaces\/.*\/runs\//.test(resp.url())) {
			fourOhFours.push(resp.url());
		}
	});

	await page.locator('[data-testid="workspace-disclosure"]').click();
	await page.locator(`[data-testid="workspace-item-${WS_B}"]`).click();

	// URL converges to the new workspace with run/session cleared.
	await expect
		.poll(
			() => {
				const params = new URLSearchParams(new URL(page.url()).search);
				return {
					ws: params.get("workspace"),
					hasRun: params.has("run"),
					hasSession: params.has("session"),
				};
			},
			{ timeout: 5_000 },
		)
		.toEqual({ ws: WS_B, hasRun: false, hasSession: false });

	// Settle for any tail fetches that might have been in flight.
	await page.waitForTimeout(500);

	expect(
		fourOhFours,
		`saw ${fourOhFours.length} 404(s) after workspace switch:\n${fourOhFours.join("\n")}`,
	).toHaveLength(0);
});
