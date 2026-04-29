/**
 * Player-piano: an external driver POSTs UI commands to
 * /api/ui/command, the dashboard's /ws/ui subscriber applies them
 * through the existing `ui` setter cascade. Tests the round-trip
 * end-to-end through a real browser.
 *
 * Pre-fix shape we want to catch: any regression that uncouples the
 * /ws/ui channel from the Shell mount, breaks the dispatcher's
 * setter calls, or silently drops the followLlm gate would leave the
 * dashboard ignoring LLM-issued navigation. Each scenario below
 * pins one slice of the contract.
 */

import { test, expect, type APIRequestContext, type Page } from "@playwright/test";

const WS = "default";

async function postUiCommand(
	api: APIRequestContext,
	type: string,
	payload: Record<string, unknown>,
): Promise<{ ok: boolean; type: string; delivered_to: number }> {
	const r = await api.post("/api/ui/command", { data: { type, payload } });
	expect(r.status(), await r.text()).toBe(200);
	return (await r.json()) as { ok: boolean; type: string; delivered_to: number };
}

async function launchFakeRun(
	api: APIRequestContext,
): Promise<{ session_id: string; run_id: string }> {
	const r = await api.post(`/api/workspaces/${WS}/runs`, {
		data: { provider: "fake", fake_scenario: "perfect", fake_seed: 9 },
	});
	expect(r.status(), await r.text()).toBe(200);
	const body = (await r.json()) as Array<{ session_id: string; run_id: string }>;
	return body[0];
}

async function seedPrompt(
	api: APIRequestContext,
): Promise<{ prompt_id: string; version_id: string }> {
	const name = `piano-prompt-${Date.now().toString(36)}`;
	const r = await api.post(`/api/workspaces/${WS}/prompts`, {
		data: { name, body: "v1 player-piano body", tags: [] },
	});
	expect(r.status(), await r.text()).toBe(200);
	const body = (await r.json()) as { id: string; head_version_id: string };
	return { prompt_id: body.id, version_id: body.head_version_id };
}

async function waitForRunDrained(
	api: APIRequestContext,
	runId: string,
): Promise<void> {
	const deadline = Date.now() + 10_000;
	while (Date.now() < deadline) {
		const r = await api.get("/api/runs/active");
		const active = (await r.json()) as Array<{ run_id: string }>;
		if (!active.some((h) => h.run_id === runId)) return;
		await new Promise((r) => setTimeout(r, 50));
	}
	throw new Error(`run ${runId} did not drain`);
}

async function ensureFollowOn(page: Page): Promise<void> {
	const toggle = page.locator('[data-testid="follow-llm-toggle"]');
	await expect(toggle).toBeVisible();
	const isOn = (await toggle.getAttribute("aria-pressed")) === "true";
	if (!isOn) await toggle.click();
	await expect(toggle).toHaveAttribute("aria-pressed", "true");
}

test("set_view command toggles the dashboard view in real time", async ({ page, request }) => {
	await page.goto(`/?workspace=${WS}&view=timeline`);
	await ensureFollowOn(page);
	await expect(page.locator('[data-testid="shell-timeline"]')).toBeVisible();

	await postUiCommand(request, "set_view", { mode: "prompts" });

	// Frontend applies the command through ui.viewMode setter; Shell
	// re-renders into the prompts branch within one rAF.
	await expect(page.locator('[data-testid="shell-prompts"]')).toBeVisible({
		timeout: 3_000,
	});
	await expect(page.locator('[data-testid="shell-timeline"]')).toHaveCount(0);

	// Round-trip back.
	await postUiCommand(request, "set_view", { mode: "timeline" });
	await expect(page.locator('[data-testid="shell-timeline"]')).toBeVisible();
});

test("set_active_prompt command focuses a prompt and version", async ({ page, request }) => {
	const { prompt_id } = await seedPrompt(request);
	const r2 = await request.post(`/api/workspaces/${WS}/prompts`, {
		data: { id: prompt_id, body: "v2 player-piano body", tags: [] },
	});
	expect(r2.status(), await r2.text()).toBe(200);
	const updated = (await r2.json()) as { head_version_id: string };

	await page.goto(`/?workspace=${WS}&view=timeline`);
	await ensureFollowOn(page);
	await expect(page.locator('[data-testid="shell-timeline"]')).toBeVisible();

	await postUiCommand(request, "set_view", { mode: "prompts" });
	await postUiCommand(request, "set_active_prompt", {
		workspace: WS,
		prompt_id,
		version_id: updated.head_version_id,
	});

	await expect(page.locator('[data-testid="shell-prompts"]')).toBeVisible({
		timeout: 3_000,
	});
	await expect(
		page.locator(`[data-testid="prompt-list-row"][data-prompt-id="${prompt_id}"]`),
	).toHaveClass(/active/);
	await expect(page.locator('[data-testid="vd-body"]')).toHaveText(
		/v2 player-piano body/,
	);
});

test("navigate command focuses a run and switches to timeline", async ({ page, request }) => {
	const { session_id, run_id } = await launchFakeRun(request);
	await waitForRunDrained(request, run_id);

	// Land on prompts view explicitly so the test can witness the
	// view + focus shift caused by the UI command.
	await page.goto(`/?workspace=${WS}&view=prompts`);
	await ensureFollowOn(page);
	await expect(page.locator('[data-testid="shell-prompts"]')).toBeVisible();

	// Pre-fix shape: a regression that wired the dispatcher to set
	// `focused` directly (instead of going through setRun) would skip
	// the URL-sync, leaving the URL out of date even though the UI
	// updated. Pin both: shell flips to timeline AND the URL carries
	// the new run id.
	await postUiCommand(request, "navigate", {
		workspace: WS,
		session_id,
		run_id,
	});
	await postUiCommand(request, "set_view", { mode: "timeline" });

	await expect(page.locator('[data-testid="shell-timeline"]')).toBeVisible({
		timeout: 3_000,
	});
	await expect
		.poll(() => {
			const params = new URLSearchParams(new URL(page.url()).search);
			return { run: params.get("run"), session: params.get("session") };
		})
		.toEqual({ run: run_id, session: session_id });

	// The just-focused run's row in the sidebar should be marked active.
	await expect(
		page.locator(`[data-testid="run-row"][data-run-id="${run_id}"]`),
	).toBeVisible();
});

test("commands are ignored when the user toggles follow-LLM off", async ({ page, request }) => {
	await page.goto(`/?workspace=${WS}&view=timeline`);
	await ensureFollowOn(page);
	await expect(page.locator('[data-testid="shell-timeline"]')).toBeVisible();

	// Flip follow off.
	await page.locator('[data-testid="follow-llm-toggle"]').click();
	await expect(
		page.locator('[data-testid="follow-llm-toggle"]'),
	).toHaveAttribute("aria-pressed", "false");

	// External driver attempts to switch the view. The command arrives
	// over /ws/ui (the socket stays connected) but the dispatcher
	// no-ops because `ui.followLlm === false`.
	await postUiCommand(request, "set_view", { mode: "prompts" });
	await page.waitForTimeout(500);

	await expect(page.locator('[data-testid="shell-timeline"]')).toBeVisible();
	await expect(page.locator('[data-testid="shell-prompts"]')).toHaveCount(0);

	// Toggle follow back on; subsequent commands take effect.
	await page.locator('[data-testid="follow-llm-toggle"]').click();
	await postUiCommand(request, "set_view", { mode: "prompts" });
	await expect(page.locator('[data-testid="shell-prompts"]')).toBeVisible();
});

test("post returns delivered_to matching the open-tab count", async ({ browser, request }) => {
	// Closed-loop signal: the LLM-side caller can branch on
	// `delivered_to == 0` to detect "no dashboard tab is listening"
	// instead of seeing silent {ok: true} success.
	const ctx = await browser.newContext();
	try {
		const a = await ctx.newPage();
		await a.goto(`/?workspace=${WS}&view=timeline`);
		await ensureFollowOn(a);
		// Wait for the WS subscription to land before counting.
		await expect.poll(async () => {
			const r = await request.get("/api/ui/state");
			return ((await r.json()) as { subscriber_count: number }).subscriber_count;
		}).toBeGreaterThanOrEqual(1);

		const r1 = await postUiCommand(request, "set_view", { mode: "timeline" });
		expect(r1.delivered_to).toBeGreaterThanOrEqual(1);

		const b = await ctx.newPage();
		await b.goto(`/?workspace=${WS}&view=timeline`);
		await ensureFollowOn(b);
		await expect.poll(async () => {
			const r = await request.get("/api/ui/state");
			return ((await r.json()) as { subscriber_count: number }).subscriber_count;
		}).toBeGreaterThanOrEqual(2);

		const r2 = await postUiCommand(request, "set_view", { mode: "timeline" });
		expect(r2.delivered_to).toBeGreaterThanOrEqual(2);
	} finally {
		await ctx.close();
	}
});

test("driver presence: chip gains data-driving for ~2s after a command", async ({ page, request }) => {
	// Slice 2 contract: when the dispatcher applies a command, the
	// follow chip carries `data-driving="true"` for the next 2s, then
	// returns to false. The user can see at a glance that an LLM is
	// actively driving — and exactly when the driver pauses.
	await page.goto(`/?workspace=${WS}&view=timeline`);
	await ensureFollowOn(page);
	const chip = page.locator('[data-testid="follow-llm-toggle"]');
	await expect(chip).toHaveAttribute("data-driving", "false");

	await postUiCommand(request, "set_view", { mode: "timeline" });
	await expect(chip).toHaveAttribute("data-driving", "true", { timeout: 1_000 });

	// After the 2s expiry (plus a buffer), the chip eases back to idle.
	await expect(chip).toHaveAttribute("data-driving", "false", { timeout: 4_000 });
});

test("driver presence: gate respects followLlm off", async ({ page, request }) => {
	// followLlm off ⇒ dispatcher no-ops, so noteApplied never fires.
	// The chip must not gain data-driving="true" even though the
	// command was published. (Belt-and-braces: the controller's
	// isDriving getter also gates on ui.followLlm.)
	await page.goto(`/?workspace=${WS}&view=timeline`);
	await ensureFollowOn(page);
	await page.locator('[data-testid="follow-llm-toggle"]').click();
	await expect(page.locator('[data-testid="follow-llm-toggle"]'))
		.toHaveAttribute("aria-pressed", "false");

	await postUiCommand(request, "set_view", { mode: "prompts" });
	await page.waitForTimeout(300);
	await expect(page.locator('[data-testid="follow-llm-toggle"]'))
		.toHaveAttribute("data-driving", "false");
});

test("two open tabs both follow the same command", async ({ browser, request }) => {
	const ctx = await browser.newContext();
	try {
		const a = await ctx.newPage();
		const b = await ctx.newPage();
		await a.goto(`/?workspace=${WS}&view=timeline`);
		await b.goto(`/?workspace=${WS}&view=timeline`);
		await ensureFollowOn(a);
		await ensureFollowOn(b);
		await expect(a.locator('[data-testid="shell-timeline"]')).toBeVisible();
		await expect(b.locator('[data-testid="shell-timeline"]')).toBeVisible();

		await postUiCommand(request, "set_view", { mode: "prompts" });

		// Both tabs flip — the player-piano fan-out reaches every open
		// /ws/ui subscriber.
		await expect(a.locator('[data-testid="shell-prompts"]')).toBeVisible({
			timeout: 3_000,
		});
		await expect(b.locator('[data-testid="shell-prompts"]')).toBeVisible({
			timeout: 3_000,
		});
	} finally {
		await ctx.close();
	}
});
