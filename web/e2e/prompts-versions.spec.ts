/**
 * Prompts versioning — covers the inline-edit create flow and the
 * unified-diff gesture that unlocks the Diff tab.
 *
 * Diff model: a single `compareBaseId` armed via per-row "diff" button;
 * the "to" side of the diff is always `activePromptVersionId`. Clicking
 * the diff button on a non-active row arms that row as the base AND
 * jumps vdTab to "diff". A regression that uncouples the diff button
 * from `ui.compareBaseId` / `ui.vdTab` would leave the tab stuck at
 * `aria-disabled="true"`.
 *
 * Pre-fix concern: the inline-edit "Save" path drives a POST that
 * appends a version. If the optimistic UI update lost the new version
 * (e.g. PromptStore cache stale, store didn't bump reloadVersion), the
 * version-list count would not advance and Diff stays unreachable.
 */

import { test, expect, type APIRequestContext } from "@playwright/test";

const WS = "default";

async function seedPrompt(api: APIRequestContext): Promise<{ prompt_id: string; name: string }> {
	const name = `e2e-versions-${Date.now().toString(36)}`;
	const r = await api.post(`/api/workspaces/${WS}/prompts`, {
		data: { name, body: "v1 body" },
	});
	expect(r.status(), await r.text()).toBe(200);
	const body = (await r.json()) as { id: string };
	return { prompt_id: body.id, name };
}

test("inline edit creates a new version and updates the version list", async ({ page, request }) => {
	const { prompt_id } = await seedPrompt(request);
	await page.goto(`/?workspace=${WS}&view=prompts`);

	// Pick our seeded prompt out of the list (others may exist from
	// other tests sharing the per-process data dir).
	await page.locator(`[data-testid="prompt-list-row"][data-prompt-id="${prompt_id}"]`).click();
	await expect(page.locator('[data-testid="version-row"]')).toHaveCount(1);

	await page.locator('[data-testid="vd-edit"]').click();
	await page.locator('[data-testid="vd-editor-textarea"]').fill("v2 body — extended");
	await page.locator('[data-testid="vd-editor-save"]').click();

	// The new version must appear in the list AND become the active
	// (most-recent) version's body. Pre-fix shape: list stuck at 1 row
	// because the store cache wasn't invalidated on POST.
	await expect(page.locator('[data-testid="version-row"]')).toHaveCount(2);
	await expect(page.locator('[data-testid="vd-body"]')).toHaveText(/v2 body — extended/);
});

test("clicking two version rows enables the Diff tab", async ({ page, request }) => {
	const { prompt_id } = await seedPrompt(request);
	// Seed a v2 directly so we don't redo the inline-edit UI path here.
	// PromptSave: `id` present → append a new version. `name` is
	// inherited from the existing prompt when the id resolves.
	const r2 = await request.post(`/api/workspaces/${WS}/prompts`, {
		data: { id: prompt_id, body: "v2 body via api" },
	});
	expect(r2.status(), await r2.text()).toBe(200);

	await page.goto(`/?workspace=${WS}&view=prompts`);
	await page.locator(`[data-testid="prompt-list-row"][data-prompt-id="${prompt_id}"]`).click();
	await expect(page.locator('[data-testid="version-row"]')).toHaveCount(2);

	const diffTab = page.locator('[data-testid="vd-tab-diff"]');
	await expect(diffTab).toHaveAttribute("aria-disabled", "true");

	// Unified diff gesture: default-active is head (the newest row, idx 0
	// since the list is sorted newest-first). Click the diff button on a
	// non-active row → that row is armed as the compare base and the
	// diff tab auto-jumps. The active version stays as it was.
	const rows = page.locator('[data-testid="version-row"]');
	await rows.nth(1).locator('[data-testid="version-row-compare"]').click();

	await expect(diffTab).toHaveAttribute("aria-disabled", "false");
	await expect(diffTab).toHaveAttribute("aria-selected", "true");
	await expect(page.locator('[data-testid="vd-diff"]')).toBeVisible();
});
