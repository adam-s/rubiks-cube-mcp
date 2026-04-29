/**
 * Stale-URL recovery: navigating directly to a (workspace, session, run)
 * tuple that doesn't exist on the backend must not leave the dashboard
 * stuck on a 404. The fix is in RunInspector — on a 404 from the
 * summary endpoint, ui.focused is cleared and the +page.svelte $effect
 * rewrites the URL without the stale params.
 *
 * The shape this test reproduces:
 *   1. User has workspace "default" with a real run X.
 *   2. URL is bookmarked as ?workspace=default&session=S&run=X.
 *   3. Workspace "default" gets renamed/deleted, OR the user navigates
 *      to ?workspace=other&session=S&run=X (manual edit, share link
 *      from a different env, etc.). The backend never had that combo.
 *   4. Page loads, hydrates state, fires the summary fetch → 404.
 *   5. Self-heal must trigger; the URL must rewrite without the dead
 *      session/run; subsequent reloads must NOT 404 again.
 */

import { test, expect } from "@playwright/test";

test("a non-existent workspace in the URL falls through to the default workspace", async ({ page }) => {
	// `+page.ts` validates the URL workspace exists before assigning it.
	// If it doesn't, it returns without setting `ui.selectedWorkspaceId`,
	// and the TopBar's load-list auto-selects "default" (or whatever the
	// first listed workspace is). The URL then converges back to a
	// usable form. Pre-fix shape: a typo'd or shared-from-deleted-env
	// workspace param caused a cascade of 404s under the missing id
	// because every consumer downstream still saw it in `ui`.
	await page.goto("/?workspace=does-not-exist-ws");
	await page.waitForFunction(
		() => new URLSearchParams(location.search).get("workspace") !== "does-not-exist-ws",
		undefined,
		{ timeout: 5_000 },
	);
	const ws = new URLSearchParams(new URL(page.url()).search).get("workspace");
	expect(ws).not.toBe("does-not-exist-ws");
	expect(ws).toBeTruthy();
});

test("stale workspace/session/run URL self-heals after the 404", async ({ page }) => {
	const ws = `default`;
	// Force a (session, run) tuple that's guaranteed not to exist in the
	// workspace. Random ids dodge any collision with real runs the
	// concurrent e2e test backend may have.
	const sess = `stale-sess-${Date.now()}`;
	const run = `stale-run-${Date.now()}`;

	const fourOhFours: string[] = [];
	page.on("response", (r) => {
		if (r.status() === 404 && /\/api\/workspaces\/.*\/runs\//.test(r.url())) {
			fourOhFours.push(r.url());
		}
	});

	await page.goto(`/?workspace=${ws}&session=${sess}&run=${run}`);

	// Allow the inspector's summary fetch + the self-heal $effect to
	// settle, plus the +page.svelte $effect to rewrite the URL.
	await page.waitForFunction(
		() => !new URLSearchParams(location.search).has("run"),
		undefined,
		{ timeout: 5_000 },
	);

	// URL is rewritten — no stale run/session left behind.
	const params = new URLSearchParams(new URL(page.url()).search);
	expect(params.get("workspace")).toBe(ws);
	expect(params.get("run")).toBeNull();
	expect(params.get("session")).toBeNull();

	// We may have observed exactly one 404 (the initial hydration fetch
	// before self-heal cleared focus), but NOT a stream of them — once
	// focus is null, the inspector stops fetching. Assert on the upper
	// bound, not on zero, because the first fetch is unavoidable: the
	// only way to know the tuple is invalid is to ask the backend.
	expect(
		fourOhFours.length,
		`saw ${fourOhFours.length} 404(s) on stale-tuple paths:\n${fourOhFours.join("\n")}`,
	).toBeLessThanOrEqual(2); // summary + maybe notes once each

	// Reload — the URL is clean now, so this load must NOT 404.
	const fourOhFoursAfterReload: string[] = [];
	page.on("response", (r) => {
		if (r.status() === 404 && /\/api\/workspaces\/.*\/runs\//.test(r.url())) {
			fourOhFoursAfterReload.push(r.url());
		}
	});
	await page.reload();
	await page.waitForTimeout(500);
	expect(fourOhFoursAfterReload).toHaveLength(0);
});
