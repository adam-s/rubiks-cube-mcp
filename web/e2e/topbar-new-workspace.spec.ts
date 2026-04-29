/**
 * "+ New workspace" user-journey coverage.
 *
 * Pre-fix bugs that originally lived in this flow:
 *  1) The "+ New workspace" button lived inside the workspace-switcher
 *     menu's dropdown. Clicking it set creating=true and Svelte
 *     synchronously swapped the button for an input. The click then
 *     bubbled to a document-level handler that read
 *     e.target.closest('[data-testid=workspace-switcher]') on the
 *     now-detached node — closest() returns null on detached elements,
 *     so the menu closed and "nothing happened".
 *  2) Pressing Escape set creating=false, but the input's onblur fired
 *     commitCreate() with the typed value still in newId, so the
 *     workspace was POSTed to the backend anyway, defeating the cancel.
 *
 * Both bugs are dead now: workspace creation moved to a modal Dialog
 * (NewWorkspaceDialog.svelte), consistent with LauncherDialog and the
 * other dashboard dialogs. The dialog lives outside the menu's DOM, so
 * neither bug class is reachable. These tests pin the new contract.
 */

import { test, expect, type Page } from "@playwright/test";

function freshId(prefix: string): string {
	return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;
}

async function openDialog(page: Page): Promise<void> {
	await page.goto("/");
	await page.locator('[data-testid="workspace-disclosure"]').click();
	await expect(page.locator('[data-testid="workspace-menu"]')).toBeVisible();
	// Wait for the list to load — clicking "+ New workspace" while
	// listStatus is still "loading" would race the locator (the button
	// only appears once the menu has its load-resolved branch).
	await expect(page.locator('[data-testid="workspace-new"]')).toBeVisible();
	await page.locator('[data-testid="workspace-new"]').click();
	await expect(page.locator('[data-testid="new-workspace-dialog"]')).toBeVisible();
}

test("clicking + New workspace opens the dialog (the original repro)", async ({ page }) => {
	await openDialog(page);
	const id = page.locator('[data-testid="new-workspace-id"]');
	await expect(id).toBeVisible();
	// The dropdown menu must be closed — having a focus-trapping dialog
	// stack on top of an open dropdown menu confuses keyboard users.
	await expect(page.locator('[data-testid="workspace-menu"]')).toHaveCount(0);
});

test("typing a valid id + Enter creates and selects the workspace", async ({ page, request }) => {
	const id = freshId("e2e-create-enter");

	await openDialog(page);
	await page.locator('[data-testid="new-workspace-id"]').fill(id);
	await page.locator('[data-testid="new-workspace-id"]').press("Enter");

	// Dialog closes on success.
	await expect(page.locator('[data-testid="new-workspace-dialog"]')).toHaveCount(0);
	// Disclosure shows the new selection.
	await expect(page.locator('[data-testid="workspace-disclosure"]')).toContainText(id, {
		timeout: 5_000,
	});
	// Backend persisted it.
	const r = await request.get(`/api/workspaces/${id}`);
	expect(r.status()).toBe(200);
});

test("clicking Create button submits", async ({ page, request }) => {
	const id = freshId("e2e-create-submit");

	await openDialog(page);
	await page.locator('[data-testid="new-workspace-id"]').fill(id);
	await page.locator('[data-testid="new-workspace-submit"]').click();

	await expect(page.locator('[data-testid="new-workspace-dialog"]')).toHaveCount(0);
	const r = await request.get(`/api/workspaces/${id}`);
	expect(r.status()).toBe(200);
});

test("Cancel button closes the dialog without creating", async ({ page, request }) => {
	const id = freshId("e2e-cancel-button");

	await openDialog(page);
	await page.locator('[data-testid="new-workspace-id"]').fill(id);
	await page.locator('[data-testid="new-workspace-cancel"]').click();

	await expect(page.locator('[data-testid="new-workspace-dialog"]')).toHaveCount(0);
	const r = await request.get(`/api/workspaces/${id}`);
	expect(r.status()).toBe(404);
});

test("Escape closes the dialog without creating", async ({ page, request }) => {
	const id = freshId("e2e-cancel-escape");

	await openDialog(page);
	await page.locator('[data-testid="new-workspace-id"]').fill(id);
	await page.keyboard.press("Escape");

	await expect(page.locator('[data-testid="new-workspace-dialog"]')).toHaveCount(0);
	// Pre-fix, the inline-input version would have POSTed the create on
	// blur even though Escape "cancelled". With the dialog, Escape is
	// owned by bits-ui and unambiguously closes without side-effects.
	const r = await request.get(`/api/workspaces/${id}`);
	expect(r.status()).toBe(404);
});

test("Submit button is disabled when the id input is empty", async ({ page }) => {
	await openDialog(page);
	await expect(page.locator('[data-testid="new-workspace-submit"]')).toBeDisabled();
	await page.locator('[data-testid="new-workspace-id"]').fill("ok-id");
	await expect(page.locator('[data-testid="new-workspace-submit"]')).toBeEnabled();
	// Whitespace alone is treated as empty by trim(); the disabled
	// branch must reflect that, otherwise a user could submit "   ".
	await page.locator('[data-testid="new-workspace-id"]').fill("   ");
	await expect(page.locator('[data-testid="new-workspace-submit"]')).toBeDisabled();
});

test("403 launch-gate surfaces a human-readable message, not raw JSON", async ({ page }) => {
	// Simulate the dashboard running without RUBIKS_DASHBOARD_ALLOW_LAUNCH=1
	// (the gate's default-off state, which `make serve` now forces on but
	// any other entrypoint may not). The pre-fix dialog dumped
	//   `HTTP 403: {"detail":"control endpoints disabled; ..."}`
	// directly. The fix routes errors through humanizeApiError, which
	// strips the wire-format wrapper and translates the launch-gate
	// failure into prose.
	await page.route("**/api/workspaces", (route) => {
		if (route.request().method() === "POST") {
			return route.fulfill({
				status: 403,
				contentType: "application/json",
				body: JSON.stringify({
					detail: "control endpoints disabled; set RUBIKS_DASHBOARD_ALLOW_LAUNCH=1",
				}),
			});
		}
		return route.continue();
	});

	await openDialog(page);
	await page.locator('[data-testid="new-workspace-id"]').fill("legitimate-id");
	await page.locator('[data-testid="new-workspace-submit"]').click();

	const err = page.locator('[data-testid="new-workspace-error"]');
	await expect(err).toBeVisible();
	await expect(err).toContainText("Read-only mode");
	await expect(err).toContainText("RUBIKS_DASHBOARD_ALLOW_LAUNCH=1");
	// The raw `HTTP 403: {...}` form must NOT leak through.
	await expect(err).not.toContainText("HTTP 403");
	await expect(err).not.toContainText('"detail"');
	// Dialog stays open so the user can see what happened.
	await expect(page.locator('[data-testid="new-workspace-dialog"]')).toBeVisible();
});

test("creating a new workspace clears focus and does NOT 404 the inspector", async ({ page, request }) => {
	// Seed a run in the default workspace so the user has something
	// focused before they switch workspaces. fake-perfect drains in <1s.
	const seed = await request.post(`/api/workspaces/default/runs`, {
		data: { provider: "fake", fake_scenario: "perfect", fake_seed: 7 },
	});
	expect(seed.status(), await seed.text()).toBe(200);
	const seeded = (await seed.json()) as Array<{ run_id: string }>;
	const runId = seeded[0].run_id;
	// Navigate WITH the workspace query param so the sidebar's run list
	// actually renders. Without ?workspace=default the page loads in
	// "Pick a workspace" mode and no run-row ever appears — earlier this
	// test depended on previous tests leaking the selection through
	// localStorage / URL state, which the per-test browser context erased.
	await page.goto("/?workspace=default&view=timeline");
	const runRow = page.locator(`[data-testid="run-row"][data-run-id="${runId}"]`);
	await expect(runRow).toBeVisible({ timeout: 10_000 });
	await runRow.click();

	// Watch for any /summary or /notes 404 — that's the regression shape.
	const fourOhFours: string[] = [];
	page.on("response", (resp) => {
		if (resp.status() === 404 && /\/api\/workspaces\/.*\/runs\//.test(resp.url())) {
			fourOhFours.push(resp.url());
		}
	});

	// Create a new workspace via the dialog, switching focus to it.
	const newId = freshId("e2e-switch");
	await page.locator('[data-testid="workspace-disclosure"]').click();
	await page.locator('[data-testid="workspace-new"]').click();
	await page.locator('[data-testid="new-workspace-id"]').fill(newId);
	await page.locator('[data-testid="new-workspace-id"]').press("Enter");

	await expect(page.locator('[data-testid="workspace-disclosure"]')).toContainText(newId, {
		timeout: 5_000,
	});

	// Settle: the inspector / cube refetch under the new workspace context.
	// If focus wasn't cleared, the run inspector requests
	//   /api/workspaces/<NEW>/sessions/<OLD_SID>/runs/<OLD_RID>/summary
	// which 404s. Settle for half a second to let those fire if they're
	// going to.
	await page.waitForTimeout(500);

	expect(
		fourOhFours,
		`saw ${fourOhFours.length} 404(s) on stale-workspace run paths after switch:\n${fourOhFours.join("\n")}`,
	).toHaveLength(0);
});

test("duplicate id surfaces 409 and keeps the dialog open", async ({ page, request }) => {
	// Pre-fix, POST /api/workspaces with an existing id silently merged
	// via the store's idempotent put and returned 200 → the dialog
	// closed "successfully" and the user thought they created a fresh
	// workspace. Now create-vs-update is split: create() refuses an
	// existing id with 409 so the dialog can show "already exists".
	const id = freshId("e2e-dup");
	const seed = await request.post("/api/workspaces", { data: { id, name: id } });
	expect(seed.status(), await seed.text()).toBe(200);

	await openDialog(page);
	await page.locator('[data-testid="new-workspace-id"]').fill(id);
	await page.locator('[data-testid="new-workspace-submit"]').click();

	// Dialog stays open; the error is visible; the wire-format JSON
	// wrapper does NOT leak through humanizeApiError.
	await expect(page.locator('[data-testid="new-workspace-dialog"]')).toBeVisible();
	const err = page.locator('[data-testid="new-workspace-error"]');
	await expect(err).toBeVisible();
	await expect(err).toContainText("already exists");
	await expect(err).not.toContainText('"detail"');
});

test("invalid slug surfaces the backend error and keeps the dialog open", async ({ page, request }) => {
	const before = (await (await request.get("/api/workspaces")).json()) as Array<{ id: string }>;

	await openDialog(page);
	await page.locator('[data-testid="new-workspace-id"]').fill("../escape");
	await page.locator('[data-testid="new-workspace-submit"]').click();

	// Dialog stays open; the user gets to see what went wrong and try
	// again with a valid slug. Pre-fix this branch swallowed the error
	// silently and just closed the menu.
	await expect(page.locator('[data-testid="new-workspace-dialog"]')).toBeVisible();
	await expect(page.locator('[data-testid="new-workspace-error"]')).toBeVisible();

	// No new workspace landed.
	const after = (await (await request.get("/api/workspaces")).json()) as Array<{ id: string }>;
	expect(after.length).toBe(before.length);
	expect(after.some((w) => w.id === "../escape" || w.id === "..escape")).toBe(false);
});
