/**
 * Run-lifecycle e2e — covers the primary CTAs through a real browser.
 * Each scenario runs against the fake-perfect provider so it's free,
 * deterministic, and exercises the full launch → events-stream → UI
 * render path.
 *
 * Scenarios:
 *  1) Create-wizard submit — clicks "+ New run", creates a prompt,
 *     creates a fake agent, launches, and asserts a new run-row appears.
 *     Catches wizard mount regressions and broken submit wiring.
 *  2) Wheel-zoom is preserved on scrub — guards the regression where
 *     the TimeStrip $effect tracked ui.currentT through its log() data
 *     factory and reset the domain on every scrub tick. Reactivity
 *     bugs of this shape are invisible to vitest+happy-dom.
 *  3) Run delete via inspector — clicks a run, two-step "armed" delete,
 *     asserts the run-row disappears from the sidebar. Catches breakage
 *     in the delete UX (arm timeout, double-click flow, run-store cache
 *     not invalidated on success).
 *
 * The DELETE-while-active 409 regression is covered by a focused pytest
 * in tests/dashboard/ — fake runs finish faster than any HTTP DELETE
 * request can land, so e2e can't reliably win that race.
 */

import { test, expect, type Page, type APIRequestContext } from "@playwright/test";

const WS = "default";

async function launchFakeRun(api: APIRequestContext): Promise<{ session_id: string; run_id: string }> {
	const r = await api.post(`/api/workspaces/${WS}/runs`, {
		data: { provider: "fake", fake_scenario: "perfect", fake_seed: 7 },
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

async function openRun(page: Page, sessionId: string, runId: string): Promise<void> {
	await page.goto(`/?workspace=${WS}&session=${sessionId}&run=${runId}`);
	const row = page.locator(`[data-testid="run-row"][data-run-id="${runId}"]`);
	await row.waitFor({ state: "visible", timeout: 10_000 });
	await row.click();
	await page.locator('[data-testid="timestrip"]').waitFor({ state: "visible" });
	// State thumbs render after events stream in. Fake-perfect emits ≥3
	// distinct cube states, so we wait for at least 2 thumbs to appear.
	await expect(page.locator('[data-testid="state-thumb"]').nth(1)).toBeVisible({
		timeout: 10_000,
	});
}

test("wheel-zoom is preserved when scrubbing the playhead", async ({ page, request }) => {
	const { session_id, run_id } = await launchFakeRun(request);
	await waitForRunDrained(request, run_id);
	await openRun(page, session_id, run_id);

	const thumbs = page.locator('[data-testid="state-thumb"]');
	const count = await thumbs.count();
	expect(count).toBeGreaterThanOrEqual(2);

	// Pick the last thumb as the witness — its px position is the most
	// sensitive to a domain reset, since a reset rescales it back to the
	// run's right edge.
	const witness = thumbs.nth(count - 1);
	const before = await witness.evaluate((el) => (el as HTMLElement).style.left);

	// Wheel-zoom in by ~3× (factor = exp(-deltaY*0.0015), so deltaY=-800
	// means factor≈0.30 → zoom in). Anchor at the leftmost thumb so the
	// witness's px position changes meaningfully on zoom.
	const strip = page.locator('[data-testid="timestrip"]');
	const stripBox = await strip.boundingBox();
	if (!stripBox) throw new Error("timestrip not laid out");
	await page.mouse.move(stripBox.x + 120, stripBox.y + stripBox.height / 2);
	for (let i = 0; i < 4; i++) {
		await page.mouse.wheel(0, -200);
	}

	// Allow the rAF that flushes the new domain to commit.
	await page.waitForTimeout(100);
	const afterZoom = await witness.evaluate((el) => (el as HTMLElement).style.left);
	expect(
		afterZoom,
		"wheel-zoom should change the witness thumb's px position (sanity)",
	).not.toBe(before);

	// Now scrub: click a thumb that (a) actually changes ui.currentT (the
	// witness is the last thumb and ui.currentT defaults there for completed
	// runs, so clicking it would be a no-op and Svelte 5 wouldn't re-fire),
	// and (b) isn't behind the sticky-left .lhead (rules out nth(0)). The
	// middle thumb satisfies both. Pre-fix, this scrub reran the domain
	// effect and snapped the witness back to its pre-zoom position.
	const scrubTarget = thumbs.nth(Math.floor(count / 2));
	await scrubTarget.click();
	await page.waitForTimeout(100);

	const afterScrub = await witness.evaluate((el) => (el as HTMLElement).style.left);
	expect(
		afterScrub,
		"scrubbing the playhead must not undo the user's wheel-zoom",
	).toBe(afterZoom);
});

function freshId(prefix: string): string {
	return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;
}

test("create wizard submit creates a run", async ({ page, request }) => {
	// How many runs exist BEFORE the click — the assertion is "exactly one
	// MORE row appears", which is robust to other tests' leftover runs in
	// the shared per-process data dir without depending on order.
	const before = (await (await request.get(`/api/workspaces/${WS}/runs/recent`)).json()) as Array<{ run_id: string }>;
	const beforeIds = new Set(before.map((r) => r.run_id));

	await page.goto("/");
	await page.locator('[data-testid="launch-button"]').click();
	const wizard = page.locator('[data-testid="create-wizard"]');
	await expect(wizard).toBeVisible();

	await page.locator('[data-testid="wizard-prompt-body"]').fill("You are a concise cube solver. Use the tools.");
	await page.locator('[data-testid="wizard-prompt-name"]').fill(freshId("e2e-run-prompt"));
	await page.locator('[data-testid="wizard-prompt-continue"]').click();
	await page.locator('[data-testid="wizard-agent-mode-new"]').click();
	await page.locator('[data-testid="wizard-agent-name"]').fill(freshId("e2e-fake-agent"));
	await page.locator('[data-testid="wizard-agent-provider"]').selectOption("fake");
	await page.locator('[data-testid="wizard-agent-continue"]').click();
	await expect(page.locator('[data-testid="wizard-step-run"]')).toBeVisible();
	await page.locator('[data-testid="wizard-run-launch"]').click();
	await expect(wizard).toHaveCount(0);

	// A new run-row must appear in the sidebar within a generous window
	// (fake-perfect finishes in <1s; we allow for ws round-trip + render).
	await expect
		.poll(
			async () => {
				const rows = await page.locator('[data-testid="run-row"]').evaluateAll((els) =>
					els.map((e) => (e as HTMLElement).dataset.runId),
				);
				return rows.find((id) => id && !beforeIds.has(id)) ?? null;
			},
			{ timeout: 10_000, message: "no new run-row appeared after launch submit" },
		)
		.not.toBeNull();
});

test("delete-run from inspector removes the row from the sidebar", async ({ page, request }) => {
	const { session_id, run_id } = await launchFakeRun(request);
	await waitForRunDrained(request, run_id);
	await openRun(page, session_id, run_id);

	const row = page.locator(`[data-testid="run-row"][data-run-id="${run_id}"]`);
	await expect(row).toBeVisible();

	const deleteBtn = page.locator('[data-testid="run-act-delete"]');
	await expect(deleteBtn).toBeVisible();
	// Two-click "armed" pattern: first click changes the label and arms
	// a 4s timeout, second click confirms. A regression in either step
	// would leave the row visible and fail this test.
	await deleteBtn.click();
	await expect(deleteBtn).toHaveAttribute("data-armed", "true");
	await deleteBtn.click();

	await expect(row).toBeHidden({ timeout: 5_000 });
});

test("a 4-run loop renders 1 row collapsed and 4 rows expanded with click-focus at both depths", async ({ page, request }) => {
	// pre-fix: an orchestrator + 3 solver runs sharing a loop_id rendered
	// as 4 sibling rows scattered chronologically. Today they collapse
	// into a single RunListItem with a chevron; expanding shows the
	// solvers indented under the orchestrator.
	//
	// The test seeds a private workspace via the API (instead of using
	// `default`) so an unrelated parallel run can't pollute the row
	// count. Cleanup is best-effort in finally{}.
	const ws = `journey-loop-${Date.now()}`;
	const cleanup = async () => {
		try { await request.delete(`/api/workspaces/${ws}`); } catch { /* ignore */ }
	};

	try {
		await request.post("/api/workspaces", { data: { id: ws, name: ws } });

		// Seed 4 runs all sharing loop_id=L1: one orchestrator + three solvers.
		// Use the fake provider so launches are free and deterministic.
		const launches: { run_id: string }[] = [];
		for (let i = 0; i < 4; i++) {
			const kind = i === 0 ? "orchestrator" : "solver";
			const r = await request.post(`/api/workspaces/${ws}/runs`, {
				data: {
					provider: "fake",
					fake_scenario: "perfect",
					fake_seed: 100 + i,
					run_meta: { loop_id: "L1", kind, iteration_index: i },
				},
			});
			expect(r.status(), await r.text()).toBe(200);
			const body = (await r.json()) as Array<{ run_id: string }>;
			launches.push(body[0]);
			await waitForRunDrained(request, body[0].run_id);
		}

		await page.goto(`/?workspace=${ws}&view=timeline`);
		const list = page.locator('[data-testid="run-list"]');
		await list.waitFor({ state: "visible", timeout: 10_000 });

		// Wait for the seeded runs to appear in the list at all.
		await expect.poll(
			async () => list.locator('[data-testid="run-row"]').count(),
			{ timeout: 10_000, message: "seeded runs never appeared in the list" },
		).toBeGreaterThan(0);

		// Collapsed: a synthesized loop-header row stands in for the
		// loop. The 4 underlying runs (1 orch + 3 solvers) are hidden
		// until the header is clicked. Pre-second-fix: the parent was
		// one specific orchestrator run and N-1 orchestrators silently
		// disappeared from the list.
		const loopHeader = list.locator('[data-testid="run-list-loop-header"]');
		await expect(loopHeader).toHaveCount(1, { timeout: 5_000 });
		await expect(list.locator('[data-testid="run-row"]')).toHaveCount(0);

		// Click the loop header — every run in the loop expands as a
		// depth=1 child. 1 orch + 3 solvers = 4 RunRows beneath the
		// header (header is NOT a RunRow; counted separately).
		await loopHeader.click();
		await expect(list.locator('[data-testid="run-row"]')).toHaveCount(4, { timeout: 5_000 });

		// Click the second solver row's body. Its run id should become
		// the focused selection (URL hydrates the `run` query param).
		const secondSolver = launches[2];
		const solverRow = list.locator(`[data-testid="run-row"][data-run-id="${secondSolver.run_id}"]`);
		await solverRow.click();
		await expect.poll(
			() => new URL(page.url()).searchParams.get("run"),
			{ timeout: 5_000, message: "click on indented solver row didn't focus its run" },
		).toBe(secondSolver.run_id);
	} finally {
		await cleanup();
	}
});
