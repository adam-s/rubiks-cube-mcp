/**
 * Sweep launch — covers the Re-run-with-axes path that's only
 * reachable from an existing run's inspector. The wizard intentionally
 * doesn't expose sweep mode (sweep semantics need a base config to
 * vary, which an existing run provides).
 *
 * Pin: clicking "Sweep…" opens the launcher prefilled with the run's
 * agent + prompt + version, switches the dialog into sweep mode, and
 * launching a 3-value axis produces three runs that share a single
 * `sweep_id` from the meta.
 */

import { test, expect, type APIRequestContext } from "@playwright/test";

const WS = "default";

async function launchSeedRun(api: APIRequestContext): Promise<{ session_id: string; run_id: string }> {
	const r = await api.post(`/api/workspaces/${WS}/runs`, {
		data: { provider: "fake", fake_scenario: "perfect", fake_seed: 100 },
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

test("Sweep button on a focused run opens the launcher in sweep mode and launches N runs sharing a sweep_id", async ({ page, request }) => {
	const { session_id, run_id } = await launchSeedRun(request);
	await waitForRunDrained(request, run_id);
	await page.goto(`/?workspace=${WS}&session=${session_id}&run=${run_id}`);
	await page.locator(`[data-testid="run-row"][data-run-id="${run_id}"]`).click();

	await page.locator('[data-testid="run-act-sweep"]').click();
	await expect(page.locator('[data-testid="launcher-dialog"]')).toBeVisible();
	await expect(page.locator('[data-testid="mode-sweep"]')).toHaveAttribute("aria-selected", "true");

	// Override the prefilled axis name with one the fake provider
	// honors (fake_seed varies the seed; the perfect scenario solves
	// for any seed so all combos finish.).
	await page.locator('[data-testid="axis-name-0"]').fill("fake_seed");
	await page.locator('[data-testid="axis-values-0"]').fill("11,22,33");

	// Preview should reflect the cartesian count.
	await expect(page.locator('[data-testid="sweep-preview"]')).toContainText("3 run");

	const before = (await (await request.get(`/api/workspaces/${WS}/runs/recent?limit=200`)).json()) as Array<{
		run_id: string;
	}>;
	const beforeIds = new Set(before.map((r) => r.run_id));

	await page.locator('[data-testid="launch-submit"]').click();
	await expect(page.locator('[data-testid="launcher-dialog"]')).toHaveCount(0);

	// Three new runs must materialize, all sharing one sweep_id.
	await expect
		.poll(
			async () => {
				const r = await request.get(`/api/workspaces/${WS}/runs/recent?limit=200`);
				const xs = (await r.json()) as Array<{ run_id: string; meta?: { sweep_id?: string | null } }>;
				const fresh = xs.filter((x) => !beforeIds.has(x.run_id));
				return fresh;
			},
			{ timeout: 10_000, message: "expected three new sweep runs" },
		)
		.toHaveLength(3);

	const after = (await (await request.get(`/api/workspaces/${WS}/runs/recent?limit=200`)).json()) as Array<{
		run_id: string;
		meta?: { sweep_id?: string | null };
	}>;
	const fresh = after.filter((x) => !beforeIds.has(x.run_id));
	const sweepIds = new Set(fresh.map((x) => x.meta?.sweep_id));
	expect(sweepIds.size, "all three new runs must share a single sweep_id").toBe(1);
	expect([...sweepIds][0]).toBeTruthy();
});
