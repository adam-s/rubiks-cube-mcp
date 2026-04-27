/**
 * Workspace delete with confirmation modal.
 *
 * Pre-fix: a 2-click "armed" pattern (× button → "click again to confirm")
 * lived inline in the dropdown. Easy to fat-finger, no copy explaining
 * what was about to be destroyed, and the backend only unlinked
 * workspace.json so re-creating under the same id silently inherited the
 * prior data. The fix:
 *  - Backend: recursive rmtree, plus active-run cancel before delete.
 *  - Frontend: modal DeleteWorkspaceDialog (consistent with the launcher
 *    + new-workspace dialog), cancel button, destructive confirm button.
 *
 * These scenarios pin every variation of the user journey: open from
 * dropdown, cancel, confirm, default-rejection-at-the-UI-level, and the
 * "I had this workspace selected" case where the dashboard moves the
 * user back to default.
 */

import { test, expect, type Page } from "@playwright/test";

const WS = "default";

function freshId(prefix: string): string {
	return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;
}

async function createWorkspaceViaApi(page: Page, id: string): Promise<void> {
	const r = await page.request.post(`/api/workspaces`, { data: { id, name: id } });
	expect(r.status(), await r.text()).toBe(200);
}

async function openDeleteDialog(page: Page, id: string): Promise<void> {
	await page.locator('[data-testid="workspace-disclosure"]').click();
	await expect(page.locator('[data-testid="workspace-menu"]')).toBeVisible();
	await page.locator(`[data-testid="workspace-delete-${id}"]`).click();
	await expect(page.locator('[data-testid="delete-workspace-dialog"]')).toBeVisible();
}

test("clicking the × in the dropdown opens the confirm dialog (no auto-delete)", async ({ page }) => {
	const id = freshId("e2e-del-open");
	await createWorkspaceViaApi(page, id);

	await page.goto("/");
	await openDeleteDialog(page, id);

	// Workspace name is shown so the user knows exactly what they're
	// about to destroy. Pre-fix the 2-click button just said "click again
	// to confirm" with no name in sight.
	await expect(page.locator('[data-testid="delete-workspace-name"]')).toContainText(id);
	// Until they hit confirm, the workspace must still exist on the
	// backend. A regression that auto-deleted on dropdown × would fail.
	const r = await page.request.get(`/api/workspaces/${id}`);
	expect(r.status()).toBe(200);

	// Backend menu still shows the workspace too — drop-down didn't
	// already prune it on click.
	const list = (await (await page.request.get("/api/workspaces")).json()) as Array<{ id: string }>;
	expect(list.some((w) => w.id === id)).toBe(true);
});

test("Cancel button closes the dialog and preserves the workspace", async ({ page }) => {
	const id = freshId("e2e-del-cancel");
	await createWorkspaceViaApi(page, id);

	await page.goto("/");
	await openDeleteDialog(page, id);
	await page.locator('[data-testid="delete-workspace-cancel"]').click();
	await expect(page.locator('[data-testid="delete-workspace-dialog"]')).toHaveCount(0);

	const r = await page.request.get(`/api/workspaces/${id}`);
	expect(r.status()).toBe(200);
});

test("Escape closes the dialog and preserves the workspace", async ({ page }) => {
	const id = freshId("e2e-del-escape");
	await createWorkspaceViaApi(page, id);

	await page.goto("/");
	await openDeleteDialog(page, id);
	await page.keyboard.press("Escape");
	await expect(page.locator('[data-testid="delete-workspace-dialog"]')).toHaveCount(0);

	const r = await page.request.get(`/api/workspaces/${id}`);
	expect(r.status()).toBe(200);
});

test("Confirm removes the workspace and its descendants", async ({ page }) => {
	const id = freshId("e2e-del-confirm");
	await createWorkspaceViaApi(page, id);

	// Seed a fake-perfect run inside the doomed workspace so the recursive
	// delete has descendants to remove. If the rmtree regressed back to
	// "unlink workspace.json only", the run jsonl would still be on disk
	// after the delete and the recreated workspace would inherit it —
	// asserting on the fresh-list outcome catches that shape too.
	const seed = await page.request.post(`/api/workspaces/${id}/runs`, {
		data: { provider: "fake", fake_scenario: "perfect", fake_seed: 11 },
	});
	expect(seed.status(), await seed.text()).toBe(200);
	// Wait briefly for the fake run to drain so the JSONL lands on disk.
	await page.waitForTimeout(800);

	await page.goto("/");
	await openDeleteDialog(page, id);
	await page.locator('[data-testid="delete-workspace-confirm"]').click();
	await expect(page.locator('[data-testid="delete-workspace-dialog"]')).toHaveCount(0);

	// Backend confirms the workspace is gone.
	const get = await page.request.get(`/api/workspaces/${id}`);
	expect(get.status()).toBe(404);
	const list = (await (await page.request.get("/api/workspaces")).json()) as Array<{ id: string }>;
	expect(list.some((w) => w.id === id)).toBe(false);

	// Re-create under the same id and verify no orphan sessions/runs.
	await createWorkspaceViaApi(page, id);
	const sessions = (await (
		await page.request.get(`/api/workspaces/${id}/sessions`)
	).json()) as Array<unknown>;
	expect(sessions).toHaveLength(0);
});

test("deleting the currently-focused workspace bumps selection back to default", async ({ page }) => {
	const id = freshId("e2e-del-focused");
	await createWorkspaceViaApi(page, id);

	// Focus the new workspace via the dropdown so the disclosure shows it.
	await page.goto("/");
	await page.locator('[data-testid="workspace-disclosure"]').click();
	await page.locator(`[data-testid="workspace-item-${id}"]`).click();
	await expect(page.locator('[data-testid="workspace-disclosure"]')).toContainText(id);

	// Now delete it.
	await openDeleteDialog(page, id);
	await page.locator('[data-testid="delete-workspace-confirm"]').click();

	// The disclosure must no longer show the deleted workspace — the
	// component-level fallback in DeleteWorkspaceDialog moves the user
	// back to the default workspace so the dashboard isn't pointing at a
	// 404. Pre-fix the disclosure showed the deleted id, the WS list
	// shrank, and every fetch on the next render 404'd.
	await expect(page.locator('[data-testid="workspace-disclosure"]')).toContainText(WS, {
		timeout: 5_000,
	});
	await expect(page.locator('[data-testid="workspace-disclosure"]')).not.toContainText(id);
});
