/**
 * Workspace switcher failure path — backend unreachable.
 *
 * Pre-fix, TopBar.loadList swallowed fetch errors and the menu was stuck
 * on "loading…" forever with no retry, no log, and no observable state
 * for a test to assert on. Both vitest (always-success fetch stubs) and
 * Playwright (always-up backend) missed this entire branch of the UI.
 *
 * This scenario uses page.route() to abort every /api/workspaces request
 * the moment vite proxies it, so the failure path is forced regardless
 * of whether the real backend is running. Asserts that the menu shows
 * the failed state, exposes a retry button, and does NOT linger on
 * `loading…`.
 */

import { test, expect } from "@playwright/test";

test("workspace switcher shows failed state when /api/workspaces is unreachable", async ({ page }) => {
	// Abort the workspace list endpoint at the network layer — simulates
	// the backend being down (TypeError: Failed to fetch on the client)
	// without needing to actually stop the e2e backend, which would also
	// break unrelated requests the page needs at boot.
	await page.route("**/api/workspaces", (route) => route.abort("failed"));

	await page.goto("/");
	await page.locator('[data-testid="workspace-disclosure"]').click();

	const failed = page.locator('[data-testid="workspace-failed"]');
	await expect(failed).toBeVisible({ timeout: 5_000 });
	await expect(failed).toContainText("couldn't reach backend");

	// `loading…` must NOT be the visible branch any more — the symptom
	// the user reported was the menu wedged on this state.
	await expect(page.locator('[data-testid="workspace-loading"]')).toHaveCount(0);

	// Retry surfaces a button; clicking it re-issues the fetch (still
	// aborted, so we re-enter the failed state). The point is that the
	// user has a control to re-try once the backend is back up — the
	// pre-fix menu offered nothing.
	const retry = page.locator('[data-testid="workspace-retry"]');
	await expect(retry).toBeVisible();
	await retry.click();
	await expect(failed).toBeVisible();
});
