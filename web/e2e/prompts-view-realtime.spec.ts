/**
 * Prompts-view realtime e2e — covers the cross-tab / external-mutation
 * propagation path that prompts view relies on.
 *
 * Pre-fix bug: the WorkspaceSocket lifetime was owned by Sidebar, which
 * is only mounted in timeline view. In prompts view there was no
 * sidebar, so no WS connection — `prompt_changed` / `agent_changed` /
 * `run_changed` broadcasts from another tab or the CLI/MCP never
 * reached the open dashboard. Users staring at prompts view saw stale
 * lists until they took a local action that bumped `ui.reloadVersion`.
 *
 * The fix hoisted the WorkspaceSocket to Shell — its lifetime now
 * tracks `selectedWorkspaceId` directly, independent of view mode.
 * This spec catches a regression by simulating an external mutation
 * (an API POST that the dashboard didn't initiate) while the user is
 * looking at prompts view, and asserting the new prompt appears
 * without any local interaction.
 */

import { test, expect, type Page, type APIRequestContext } from "@playwright/test";

const WS = "default";

function freshId(prefix: string): string {
	return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;
}

async function externalCreatePrompt(api: APIRequestContext, name: string): Promise<string> {
	const r = await api.post(`/api/workspaces/${WS}/prompts`, {
		data: { name, body: "external prompt body — created via direct API", tags: [] },
	});
	expect(r.status(), await r.text()).toBe(200);
	const body = (await r.json()) as { id: string };
	return body.id;
}

test("prompts view sees externally-created prompts via WorkspaceSocket", async ({ page, request }) => {
	// Land in prompts view — bare URL with workspace selector triggers
	// the prompts default per +page.ts.
	await page.goto(`/?workspace=${WS}&view=prompts`);
	await expect(page.locator('[data-testid="shell-prompts"]')).toBeVisible();

	// Sanity: capture the current prompt-list state. We don't care about
	// exact contents — only that our externally-created one appears
	// AFTER the POST without any click in the dashboard.
	const externalName = freshId("external-prompt");

	// Simulate an external actor (CLI tool, MCP server, another tab)
	// publishing a prompt. The backend broadcasts `prompt_changed` over
	// the workspace WS. Pre-fix, the dashboard wasn't listening because
	// no socket was attached in prompts view.
	await externalCreatePrompt(request, externalName);

	// The prompt-list should pick it up via WS → ui.bumpReload() →
	// PromptsView's $effect refetch. No click required.
	await expect(
		page.locator('[data-testid="prompt-list"]').getByText(externalName, { exact: false }),
	).toBeVisible({ timeout: 5_000 });
});
