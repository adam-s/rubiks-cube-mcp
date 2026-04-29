/**
 * Design-system contract checks. Runs against the dev frontend; does NOT
 * depend on the backend (uses page.route to abort /api/workspaces so the
 * topbar dropdown enters its failure state — that path opens the popover
 * we want to inspect, no real backend needed).
 *
 * The point of these assertions is to lock down visual contracts the
 * design sweep promised, so a future edit that drifts from the charter
 * (e.g. removes a token, restores a Tailwind default radius, drops a
 * border on a popover surface) breaks loudly. Functional e2e tests pass
 * on broken design — that's the gap this file closes.
 */

import { test, expect } from "@playwright/test";

// SvelteKit dev injects app.css via the layout; in dev mode the CSS shows
// up after the first paint. Wait for `--accent` to be a non-empty string
// before reading anything else, otherwise getPropertyValue returns ""
// when called too early.
async function waitForTokens(page: import("@playwright/test").Page) {
	await page.waitForFunction(
		() => getComputedStyle(document.documentElement).getPropertyValue("--accent").trim().length > 0,
		null,
		{ timeout: 5_000 },
	);
}

test.describe("design tokens — surfaces & radii resolve to the charter values", () => {
	test("root tokens are present and resolve", async ({ page }) => {
		await page.goto("/");
		await waitForTokens(page);
		const tokens = await page.evaluate(() => {
			const r = getComputedStyle(document.documentElement);
			return {
				accent: r.getPropertyValue("--accent").trim(),
				accentSoft: r.getPropertyValue("--accent-soft").trim(),
				accentStrong: r.getPropertyValue("--accent-strong").trim(),
				radiusSm: r.getPropertyValue("--radius-sm").trim(),
				radiusMd: r.getPropertyValue("--radius-md").trim(),
				radiusLg: r.getPropertyValue("--radius-lg").trim(),
				radiusXl: r.getPropertyValue("--radius-xl").trim(),
				surfaceCanvas: r.getPropertyValue("--surface-canvas").trim(),
				surfaceElement: r.getPropertyValue("--surface-element").trim(),
				borderElement: r.getPropertyValue("--border-element").trim(),
				faceU: r.getPropertyValue("--face-U").trim(),
				faceR: r.getPropertyValue("--face-R").trim(),
				motionSnap: r.getPropertyValue("--motion-snap").trim(),
				fontSans: r.getPropertyValue("--font-sans").trim(),
				fontMono: r.getPropertyValue("--font-mono").trim(),
				chromeTopbar: r.getPropertyValue("--chrome-topbar").trim(),
				stripThumbW: r.getPropertyValue("--strip-thumb-w").trim(),
			};
		});
		// Charter values — locked.
		expect(tokens.accent).toBe("hsl(205 90% 60%)");
		expect(tokens.accentSoft).toContain("0.18");
		expect(tokens.radiusSm).toBe("0");
		expect(tokens.radiusMd).toBe("2px");
		expect(tokens.radiusLg).toBe("4px");
		expect(tokens.radiusXl).toBe("4px");
		expect(tokens.surfaceCanvas).toBe("hsl(0 0% 10%)");
		expect(tokens.surfaceElement).toBe("hsl(0 0% 18%)");
		expect(tokens.borderElement).toBe("hsl(0 0% 28%)");
		expect(tokens.faceU).toBe("#ffffff");
		expect(tokens.faceR).toBe("#ff0000");
		expect(tokens.motionSnap).toBe("80ms");
		expect(tokens.fontSans).toMatch(/system-ui/);
		expect(tokens.fontMono).toMatch(/JetBrains Mono/);
		expect(tokens.chromeTopbar).toBe("33px");
		expect(tokens.stripThumbW).toBe("64px");
	});

	test("filter chip is square-cornered, on-grid, not a pill", async ({ page }) => {
		await page.goto("/?view=timeline");
		await waitForTokens(page);
		const chip = page.locator('.dash-filter-word').first();
		await expect(chip).toBeVisible();
		const cs = await chip.evaluate((el) => {
			const s = getComputedStyle(el);
			return { borderRadius: s.borderRadius, height: s.height, padding: s.padding };
		});
		expect(cs.borderRadius).toBe("2px"); // not 11px (pill)
		expect(cs.height).toBe("18px");      // badge-compact
		expect(cs.padding).toBe("0px 6px");  // on grid
	});

	test("active sidebar tab uses cyan accent underline, not white", async ({ page }) => {
		await page.goto("/?view=timeline");
		await waitForTokens(page);
		const tab = page.locator('.dash-tab.active').first();
		await expect(tab).toBeVisible();
		const c = await tab.evaluate((el) => getComputedStyle(el).borderBottomColor);
		// Expect a cyan-ish color (saturated blue), not near-white. Reject any
		// rgb where R≈G≈B above 200 (the previous border-primary white-on-dark).
		const m = c.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/);
		expect(m, `borderBottomColor: ${c}`).not.toBeNull();
		const [, R, G, B] = m!.map(Number);
		// blue-cyan dominance
		expect(B).toBeGreaterThan(R);
		expect(B).toBeGreaterThan(150);
	});

	test("workspace popover has full border + panel radius (charter: borders carry separation)", async ({ page }) => {
		// Force the failure path so the popover opens without a real backend
		// being involved — same trick as topbar-workspace-failure.spec.ts.
		await page.route("**/api/workspaces", (route) => route.abort("failed"));
		await page.goto("/");
		await page.locator('[data-testid="workspace-disclosure"]').click();
		const menu = page.locator('[data-testid="workspace-menu"]');
		await expect(menu).toBeVisible();
		const cs = await menu.evaluate((el) => {
			const s = getComputedStyle(el);
			return {
				borderTopWidth: s.borderTopWidth,
				borderRightWidth: s.borderRightWidth,
				borderBottomWidth: s.borderBottomWidth,
				borderLeftWidth: s.borderLeftWidth,
				borderRadius: s.borderRadius,
				background: s.backgroundColor,
			};
		});
		// All four sides must have a border — the regression was a top-only
		// border that made the popover look like floating text.
		expect(cs.borderTopWidth).toBe("1px");
		expect(cs.borderRightWidth).toBe("1px");
		expect(cs.borderBottomWidth).toBe("1px");
		expect(cs.borderLeftWidth).toBe("1px");
		// Panel-class surface ⇒ radius-lg (4px), not 0 (data) or 2 (control).
		expect(cs.borderRadius).toBe("4px");
		// And must have a real background (not transparent overlay).
		expect(cs.background).not.toBe("rgba(0, 0, 0, 0)");
	});

	test("shadcn Button uses control radius (2px), not the consumer rounded-lg (8px)", async ({ page }) => {
		// The shadcn Button primitive only renders inside dialogs. Open the
		// New Workspace dialog (via TopBar's "+ New workspace" item) so we
		// have a real Button to inspect.
		await page.goto("/");
		await waitForTokens(page);
		await page.locator('[data-testid="workspace-disclosure"]').click();
		await page.locator('[data-testid="workspace-new"]').click();
		const dialogBtn = page.locator('[data-slot="dialog-content"] [data-slot="button"]').first();
		await expect(dialogBtn).toBeVisible();
		const r = await dialogBtn.evaluate((el) => getComputedStyle(el).borderRadius);
		expect(r).toBe("2px");
	});

	test("dialog content panel uses radius-lg (4px) — panel-class surface", async ({ page }) => {
		await page.goto("/");
		await waitForTokens(page);
		await page.locator('[data-testid="workspace-disclosure"]').click();
		await page.locator('[data-testid="workspace-new"]').click();
		const content = page.locator('[data-slot="dialog-content"]').first();
		await expect(content).toBeVisible();
		const r = await content.evaluate((el) => getComputedStyle(el).borderRadius);
		expect(r).toBe("4px");
	});
});
