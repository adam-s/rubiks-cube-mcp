/**
 * Create-wizard behavior — the user-facing "+ New run" path.
 *
 * Scenarios:
 *  1) Provider dropdown contains exactly openai | claude_code | fake in
 *     the order exported by ModelRegistry.PROVIDERS.
 *  2) A fresh workspace journey can create a prompt, create a fake agent,
 *     launch a fake run, and land in the timeline with a new row.
 */

import { test, expect } from "@playwright/test";

function freshId(prefix: string): string {
	return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;
}

async function reachAgentStep(page: import("@playwright/test").Page, namePrefix = "e2e-prompt") {
	await page.goto("/");
	await page.locator('[data-testid="launch-button"]').click();
	await expect(page.locator('[data-testid="create-wizard"]')).toBeVisible();
	await page.locator('[data-testid="wizard-prompt-body"]').fill("You are a concise cube solver. Use the tools.");
	await page.locator('[data-testid="wizard-prompt-name"]').fill(freshId(namePrefix));
	await page.locator('[data-testid="wizard-prompt-continue"]').click();
	await expect(page.locator('[data-testid="wizard-step-agent"]')).toBeVisible();
}

test("create wizard provider dropdown contains the supported providers", async ({ page }) => {
	await reachAgentStep(page);
	await page.locator('[data-testid="wizard-agent-mode-new"]').click();
	const opts = await page
		.locator('[data-testid="wizard-agent-provider"] option')
		.evaluateAll((els) => els.map((e) => (e as HTMLOptionElement).value));
	expect(opts).toEqual(["openai", "claude_code", "fake"]);
});

test("fresh create wizard journey launches a fake run", async ({ page, request }) => {
	const before = (await (await request.get("/api/workspaces/default/runs/recent")).json()) as Array<{ run_id: string }>;
	const beforeIds = new Set(before.map((r) => r.run_id));

	await reachAgentStep(page, "e2e-run-prompt");
	await page.locator('[data-testid="wizard-agent-mode-new"]').click();
	await page.locator('[data-testid="wizard-agent-name"]').fill(freshId("e2e-fake-agent"));
	await page.locator('[data-testid="wizard-agent-provider"]').selectOption("fake");
	await page.locator('[data-testid="wizard-agent-continue"]').click();
	await expect(page.locator('[data-testid="wizard-step-run"]')).toBeVisible();
	await page.locator('[data-testid="wizard-run-launch"]').click();
	await expect(page.locator('[data-testid="create-wizard"]')).toHaveCount(0);

	await expect
		.poll(
			async () => {
				const rows = await page.locator('[data-testid="run-row"]').evaluateAll((els) =>
					els.map((e) => (e as HTMLElement).dataset.runId),
				);
				return rows.find((id) => id && !beforeIds.has(id)) ?? null;
			},
			{ timeout: 10_000, message: "no new run-row appeared after wizard launch" },
		)
		.not.toBeNull();
});
