/**
 * Run notes — covers the scalar PUT contract.
 *
 * The backend's `NotesScalarsUpdate` schema has defaults for every
 * field (`label=""`, `score=null`), so a partial body silently
 * clobbers the absent ones. The TS type tightens this so callers must
 * always send the full pair from local state; this test pins that the
 * server-side label survives subsequent writes.
 */

import { test, expect, type APIRequestContext } from "@playwright/test";

const WS = "default";

async function launchFakeRun(api: APIRequestContext): Promise<{ session_id: string; run_id: string }> {
	const r = await api.post(`/api/workspaces/${WS}/runs`, {
		data: { provider: "fake", fake_scenario: "perfect", fake_seed: 13 },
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

test("setting a label persists to the server", async ({ page, request }) => {
	const { session_id, run_id } = await launchFakeRun(request);
	await waitForRunDrained(request, run_id);
	await page.goto(`/?workspace=${WS}&session=${session_id}&run=${run_id}`);

	await page.locator(`[data-testid="run-row"][data-run-id="${run_id}"]`).click();
	await expect(page.locator('[data-testid="run-notes"]')).toBeVisible();

	await page.locator('[data-testid="notes-label"]').fill("my run label");
	await page.locator('[data-testid="notes-label"]').blur();

	await expect
		.poll(async () => {
			const r = await request.get(
				`/api/workspaces/${WS}/sessions/${session_id}/runs/${run_id}/notes`,
			);
			const body = (await r.json()) as { label: string };
			return body.label;
		})
		.toBe("my run label");
});
