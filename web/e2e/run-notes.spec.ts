/**
 * Run notes — covers the scalar PUT contract that broke in production
 * before the fix.
 *
 * Pre-fix bug: `RunNotes.persistScalars` sent partial bodies like
 * `{ tags: [...] }`. The backend's `NotesScalarsUpdate` schema has
 * defaults for every field (`label=""`, `tags=[]`, `score=null`),
 * so any partial silently clobbered the absent ones. Adding a tag
 * wiped the label; blurring a label wiped the tags. Locally the UI
 * looked fine because it kept its own state, but the server side
 * (and any reload) lost the unspecified fields.
 *
 * The fix tightened `NotesScalars` to require all three fields and
 * rewired `persistScalars` to always send the full triple from local
 * component state.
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

test("editing a tag does not clobber a previously set label", async ({ page, request }) => {
	const { session_id, run_id } = await launchFakeRun(request);
	await waitForRunDrained(request, run_id);
	await page.goto(`/?workspace=${WS}&session=${session_id}&run=${run_id}`);

	await page.locator(`[data-testid="run-row"][data-run-id="${run_id}"]`).click();
	await expect(page.locator('[data-testid="run-notes"]')).toBeVisible();

	// Set the label first.
	await page.locator('[data-testid="notes-label"]').fill("my run label");
	await page.locator('[data-testid="notes-label"]').blur();

	// Confirm the label persisted via the server (not the local component
	// state, which is what masked the bug for a long time).
	await expect
		.poll(async () => {
			const r = await request.get(
				`/api/workspaces/${WS}/sessions/${session_id}/runs/${run_id}/notes`,
			);
			const body = (await r.json()) as { label: string };
			return body.label;
		})
		.toBe("my run label");

	// Now add a tag. Pre-fix this PUT carried `{ tags: [...] }` only,
	// and the backend filled `label=""`, blowing away "my run label".
	await page.locator('[data-testid="notes-tag-input"]').fill("alpha");
	await page.locator('[data-testid="notes-tag-input"]').press("Enter");

	// The SERVER must still have the label intact.
	await expect
		.poll(async () => {
			const r = await request.get(
				`/api/workspaces/${WS}/sessions/${session_id}/runs/${run_id}/notes`,
			);
			const body = (await r.json()) as { label: string; tags: string[] };
			return body;
		})
		.toEqual(expect.objectContaining({ label: "my run label", tags: ["alpha"] }));
});

test("tag input keeps focus after Enter so consecutive tags can be typed", async ({ page, request }) => {
	const { session_id, run_id } = await launchFakeRun(request);
	await waitForRunDrained(request, run_id);
	await page.goto(`/?workspace=${WS}&session=${session_id}&run=${run_id}`);

	await page.locator(`[data-testid="run-row"][data-run-id="${run_id}"]`).click();
	const tagInput = page.locator('[data-testid="notes-tag-input"]');
	await expect(tagInput).toBeVisible();

	await tagInput.fill("first");
	await tagInput.press("Enter");
	// After commit, the input must still own focus so the user can
	// keep typing the next tag without re-clicking the field. Pre-fix
	// the rerender that the each-block triggered detached the input
	// briefly and focus drifted to <body>.
	await expect(tagInput).toBeFocused();

	await tagInput.fill("second");
	await tagInput.press("Enter");
	await expect(tagInput).toBeFocused();

	await expect
		.poll(async () => {
			const r = await request.get(
				`/api/workspaces/${WS}/sessions/${session_id}/runs/${run_id}/notes`,
			);
			return ((await r.json()) as { tags: string[] }).tags;
		})
		.toEqual(["first", "second"]);
});
