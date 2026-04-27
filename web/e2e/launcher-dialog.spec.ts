/**
 * Launcher-dialog behavior — assertions that used to live in
 * web/tests/LauncherDialog.test.ts as regexes against the .svelte source.
 * Source-text checks pass against dead markup, broken bindings, or
 * disabled expressions that render incorrectly. Real-browser assertions
 * catch all three failure modes.
 *
 * Scenarios:
 *  1) Provider dropdown contains exactly fake | openai | claude_code in
 *     that order. The set is duplicated between the dialog and the
 *     control-plane provider switch — drift here is silent.
 *  2) Sweep submit is disabled when combos exceed MAX_SWEEP_COMBOS (64).
 *     Catches a regression where the disabled expression evaluates to
 *     false even though the cap warning shows.
 */

import { test, expect } from "@playwright/test";

test("launcher dialog provider dropdown contains the supported providers", async ({ page }) => {
	await page.goto("/");
	await page.locator('[data-testid="launch-button"]').click();
	await expect(page.locator('[data-testid="launcher-dialog"]')).toBeVisible();

	const opts = await page
		.locator('[data-testid="provider-select"] option')
		.evaluateAll((els) => els.map((e) => (e as HTMLOptionElement).value));
	expect(opts).toEqual(["fake", "openai", "claude_code"]);
});

test("launcher dialog disables submit when sweep exceeds MAX_SWEEP_COMBOS", async ({ page }) => {
	await page.goto("/");
	await page.locator('[data-testid="launch-button"]').click();
	await expect(page.locator('[data-testid="launcher-dialog"]')).toBeVisible();

	// Switch to sweep mode and seed an axis whose cardinality exceeds the
	// cap. 81 distinct seed values × the existing default axis row is
	// guaranteed to blow past 64. The sweep-cap-warning + the disabled
	// state on the submit button are the two visible signals; we assert
	// both so a regression on either gets named specifically.
	await page.locator('[data-testid="mode-sweep"]').click();
	await page.locator('[data-testid="axis-name-0"]').fill("seed");
	const manyValues = Array.from({ length: 81 }, (_, i) => String(i)).join(",");
	await page.locator('[data-testid="axis-values-0"]').fill(manyValues);

	await expect(page.locator('[data-testid="sweep-cap-warning"]')).toBeVisible();
	await expect(page.locator('[data-testid="launch-submit"]')).toBeDisabled();
});
