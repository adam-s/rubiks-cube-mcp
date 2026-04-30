/**
 * Cold-load smoke contract: opening the dashboard against a backend
 * whose data dir was written *under a previous schema* must produce
 * zero 5xx responses and zero console errors as the default views
 * populate.
 *
 * This spec is the regression test for the schema-rotation class of
 * bug. Removing a field from a backend dataclass without making the
 * loader tolerant of legacy on-disk JSON silently 5xx's every existing
 * record, but the unit suite uses `isolated_data_dir` fixtures that
 * always write the *current* schema — so every isolated test still
 * goes green while the user's real data dir is broken. Test setup
 * plants one workspace.json and one prompt JSON containing a *legacy*
 * `tags` field (the field the recent removal pulled out) before the
 * page loads, so a future loader regression that fails to ignore the
 * unknown key surfaces here as a 5xx.
 *
 * What this spec catches:
 *  - any /api/* response with status >= 500 during a cold journey
 *    (workspace list, prompts list, agents list, recent runs)
 *  - any browser-side `console.error` (uncaught exceptions, unhandled
 *    promise rejections, fetch failures the UI surfaces with logErr).
 *
 * Failure mode is "fail the test with the offending URL/message" — not
 * "warn and continue" — because either signal is a real defect.
 */

import { test, expect, type ConsoleMessage, type Response } from "@playwright/test";
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const DATA_DIR = process.env.PW_E2E_DATA_DIR;
if (!DATA_DIR) {
	throw new Error(
		"PW_E2E_DATA_DIR not set — playwright.config.ts must export the e2e data dir to the test process before this spec can plant fixtures.",
	);
}

// Plant legacy-shape JSON before the backend lists it. `tags` is no
// longer a field on Workspace or PromptVersion; the loader must ignore
// it. The future-proof field `_extra_future_field` simulates a
// forward-compat scenario (older backend reading newer JSON).
test.beforeAll(() => {
	const wsId = "legacy-fixture-ws";
	const wsDir = join(DATA_DIR!, "workspaces", wsId);
	mkdirSync(wsDir, { recursive: true });

	writeFileSync(
		join(wsDir, "workspace.json"),
		JSON.stringify({
			id: wsId,
			name: "Legacy fixture",
			description: "",
			default_provider: null,
			default_model: null,
			default_tool_set: null,
			tags: ["legacy", "removed"],
			_extra_future_field: "ignored",
			created_ns: 1,
			updated_ns: 2,
		}),
		"utf-8",
	);

	const promptsDir = join(wsDir, "prompts");
	mkdirSync(promptsDir, { recursive: true });
	writeFileSync(
		join(promptsDir, "p-legacy.json"),
		JSON.stringify({
			id: "p-legacy",
			name: "legacy",
			head_version_id: "v1",
			versions: [
				{
					id: "v1",
					name: "legacy",
					body: "...",
					variables: [],
					version: 1,
					parent_version_id: null,
					created_ns: 100,
					tags: ["foo", "bar"],
					_future_field: "ignored",
				},
			],
		}),
		"utf-8",
	);
});

test("cold-load journey produces no 5xx and no console errors against legacy data", async ({ page }) => {
	const failures: { kind: "5xx" | "console"; detail: string }[] = [];

	page.on("console", (msg: ConsoleMessage) => {
		if (msg.type() !== "error") return;
		const text = msg.text();
		// Browsers log every failed resource as console.error with a
		// fixed prefix shape — `Failed to load resource: the server
		// responded with a status …` or `… net::ERR_…`. Those are
		// already covered by the `response` listener below for 5xx,
		// and 404s on static assets are noise. Filter ONLY that
		// browser-emitted line by anchoring the regex at start AND
		// requiring the known tails — without the anchors, an app
		// `logErr(..., "Failed to load resource: …")` carrying the
		// same phrase would also be swallowed.
		if (
			/^Failed to load resource: (the server responded|net::)/i.test(
				text,
			)
		) {
			return;
		}
		failures.push({ kind: "console", detail: text });
	});
	page.on("pageerror", (err) => {
		failures.push({ kind: "console", detail: `uncaught: ${err.message}` });
	});
	page.on("response", (resp: Response) => {
		if (resp.status() >= 500) {
			failures.push({ kind: "5xx", detail: `${resp.status()} ${resp.url()}` });
		}
	});

	// Visit timeline view first — exercises the workspace list and the
	// run-list bootstrap.
	await page.goto("/?view=timeline&workspace=legacy-fixture-ws");
	await expect(page.locator('[data-testid="sidebar"]')).toBeVisible();
	await expect(page.locator('[data-testid="run-list"]')).toBeVisible();

	// Visit prompts view — exercises GET /prompts which 500'd in the
	// field-removal regression we're pinning.
	await page.goto("/?view=prompts&workspace=legacy-fixture-ws");
	await expect(page.locator('[data-testid="prompt-list"]')).toBeVisible();
	await page.waitForLoadState("networkidle");

	// Timeline view — exercises recent-runs endpoint and sidebar
	// rendering. The library tab was removed in the sidebar-tabs
	// simplification; the run list is now the only sidebar surface.
	await page.goto("/?view=timeline&workspace=legacy-fixture-ws");
	await page.waitForLoadState("networkidle");

	if (failures.length > 0) {
		const lines = failures.map((f) => `  [${f.kind}] ${f.detail}`).join("\n");
		throw new Error(`Cold-load journey produced failures:\n${lines}`);
	}
});
