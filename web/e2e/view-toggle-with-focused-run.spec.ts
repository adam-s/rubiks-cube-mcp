/**
 * View toggle while a run is focused.
 *
 * Pre-fix bug: clicking the "prompts" tab on a URL like
 *   /?workspace=…&session=…&run=…&view=timeline
 * did nothing. The setter ran, but +page.svelte's URL-sync $effect
 * fired a `goto()` to drop the now-redundant `view=timeline` param,
 * which re-ran +page.ts's load handler. That handler had:
 *   ui.viewMode = view === "timeline" || run ? "timeline" : "prompts";
 * so as long as `run` was in the URL it forced viewMode back to
 * timeline on every navigation — toggling to prompts reverted within
 * one rAF.
 *
 * The fix has two halves: (1) the URL-sync effect now writes
 * `view=prompts` explicitly when a run is in focus, so the round-trip
 * carries the user's choice; (2) the load handler treats explicit
 * `view=prompts` as the winning signal, falling back to the
 * "run implies timeline" heuristic only for unparametrized URLs.
 */

import { test, expect, type APIRequestContext } from "@playwright/test";

const WS = "default";

async function launchFakeRun(api: APIRequestContext): Promise<{ session_id: string; run_id: string }> {
	const r = await api.post(`/api/workspaces/${WS}/runs`, {
		data: { provider: "fake", fake_scenario: "perfect", fake_seed: 4242 },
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

test("toggle prompts↔timeline while a run is focused round-trips cleanly", async ({ page, request }) => {
	const { session_id, run_id } = await launchFakeRun(request);
	await waitForRunDrained(request, run_id);
	await page.goto(`/?workspace=${WS}&session=${session_id}&run=${run_id}&view=timeline`);
	await expect(page.locator('[data-testid="shell-timeline"]')).toBeVisible();

	// Click prompts. Pre-fix this reverted within one tick.
	await page.locator('[data-testid="view-toggle-prompts"]').click();
	await expect(page.locator('[data-testid="shell-prompts"]')).toBeVisible();
	await expect(page.locator('[data-testid="shell-timeline"]')).toHaveCount(0);

	// URL must carry both the explicit view=prompts AND the run/session
	// params (so toggling back to timeline restores focus).
	await expect
		.poll(() => {
			const params = new URLSearchParams(new URL(page.url()).search);
			return {
				view: params.get("view"),
				run: params.get("run"),
				session: params.get("session"),
			};
		})
		.toEqual({ view: "prompts", run: run_id, session: session_id });

	// Toggle back to timeline. Run focus must still be in URL.
	await page.locator('[data-testid="view-toggle-timeline"]').click();
	await expect(page.locator('[data-testid="shell-timeline"]')).toBeVisible();
	await expect(page.locator('[data-testid="shell-prompts"]')).toHaveCount(0);
	await expect
		.poll(() => {
			const params = new URLSearchParams(new URL(page.url()).search);
			return { view: params.get("view"), run: params.get("run") };
		})
		.toEqual({ view: "timeline", run: run_id });
});

test("explicit view=prompts in the URL is respected even when run is set", async ({ page, request }) => {
	const { session_id, run_id } = await launchFakeRun(request);
	await waitForRunDrained(request, run_id);

	await page.goto(`/?workspace=${WS}&session=${session_id}&run=${run_id}&view=prompts`);
	// Pre-fix the load handler would override `view=prompts` because
	// `run` was present, and shellTimeline would mount instead.
	await expect(page.locator('[data-testid="shell-prompts"]')).toBeVisible();
	await expect(page.locator('[data-testid="shell-timeline"]')).toHaveCount(0);

	// Reload the same URL — same outcome (the user-shared link must be
	// stable across reloads; pre-fix it would flip to timeline).
	await page.reload();
	await expect(page.locator('[data-testid="shell-prompts"]')).toBeVisible();
});
