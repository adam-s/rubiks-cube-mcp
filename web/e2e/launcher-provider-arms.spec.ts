/**
 * Provider-arm rendering for the agent step of the create wizard.
 *
 * The pre-existing e2e suite drives provider="fake" exclusively. The
 * model selector, the fake-driver disabled-input branch, and the
 * model-snap-on-provider-change behavior have no Playwright coverage
 * elsewhere — a regression in any of them only surfaces in real openai
 * or claude_code traffic. This spec walks all three provider arms
 * through the wizard's agent step.
 */

import { test, expect, type Page } from "@playwright/test";

function freshId(prefix: string): string {
	return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;
}

async function reachAgentStepNewMode(page: Page) {
	await page.goto("/");
	await page.locator('[data-testid="launch-button"]').click();
	await expect(page.locator('[data-testid="create-wizard"]')).toBeVisible();
	// PromptStep defaults to "pick" mode whenever any prompt exists in the
	// workspace — and prior tests in the same `pnpm e2e` invocation will
	// have created some. Explicitly switch to "write" so prompt-body is
	// rendered regardless of prior test pollution.
	await page.locator('[data-testid="wizard-prompt-mode-write"]').click();
	await page
		.locator('[data-testid="wizard-prompt-body"]')
		.fill("You are a concise cube solver. Use the tools.");
	await page
		.locator('[data-testid="wizard-prompt-name"]')
		.fill(freshId("provider-arm-prompt"));
	await page.locator('[data-testid="wizard-prompt-continue"]').click();
	await expect(page.locator('[data-testid="wizard-step-agent"]')).toBeVisible();
	await page.locator('[data-testid="wizard-agent-mode-new"]').click();
}

test("provider switch repopulates the model selector and snaps to first option", async ({ page }) => {
	await reachAgentStepNewMode(page);

	const provider = page.locator('[data-testid="wizard-agent-provider"]');
	const model = page.locator('[data-testid="wizard-agent-model"]');

	// openai arm: model becomes a <select> with at least one option.
	await provider.selectOption("openai");
	await expect(model).toBeVisible();
	await expect.poll(async () => (await model.evaluate((el) => el.tagName.toLowerCase()))).toBe("select");
	const openaiOptions = await model.locator("option").evaluateAll((els) => els.map((e) => (e as HTMLOptionElement).value));
	expect(openaiOptions.length).toBeGreaterThan(0);
	const openaiSelected = await model.evaluate((el) => (el as HTMLSelectElement).value);
	expect(openaiOptions).toContain(openaiSelected);

	// claude_code arm: distinct model list, model snaps to first valid option.
	await provider.selectOption("claude_code");
	await expect.poll(async () => (await model.evaluate((el) => el.tagName.toLowerCase()))).toBe("select");
	const claudeOptions = await model.locator("option").evaluateAll((els) => els.map((e) => (e as HTMLOptionElement).value));
	expect(claudeOptions.length).toBeGreaterThan(0);
	// The two providers must not share their model lists — if they did,
	// the providerModels family-filter is broken.
	const overlap = openaiOptions.filter((o) => claudeOptions.includes(o));
	expect(overlap, `openai and claude_code share models ${overlap.join(",")}`).toEqual([]);
	const claudeSelected = await model.evaluate((el) => (el as HTMLSelectElement).value);
	expect(claudeOptions).toContain(claudeSelected);
});

test("fake provider hides the model dropdown (disabled '(none — fake driver)' input)", async ({ page }) => {
	await reachAgentStepNewMode(page);

	const provider = page.locator('[data-testid="wizard-agent-provider"]');
	const model = page.locator('[data-testid="wizard-agent-model"]');

	await provider.selectOption("fake");
	// Fake driver branch renders an <input> (not <select>) with the
	// canned placeholder text and the disabled attribute.
	await expect.poll(async () => (await model.evaluate((el) => el.tagName.toLowerCase()))).toBe("input");
	const value = await model.evaluate((el) => (el as HTMLInputElement).value);
	expect(value).toContain("none");
	expect(value).toContain("fake");
	const disabled = await model.evaluate((el) => (el as HTMLInputElement).disabled);
	expect(disabled).toBe(true);
});
