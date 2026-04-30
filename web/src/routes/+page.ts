import type { PageLoad } from "./$types";
import { workspaceStore } from "$lib/assets/WorkspaceStore";
import { ui } from "$lib/stores/ui.svelte";

export const ssr = false;
export const prerender = false;

/**
 * Hydrate selection from query params. Phase 8 hardening: validate that
 * the workspace in the URL still exists before assigning to `ui`. A
 * stale URL (workspace deleted from another tab; bookmarked URL pointing
 * at a now-gone workspace) used to cause every inspector to issue
 * 404-storm requests under the missing workspace's id. Hard-fail the
 * URL in that case and let the app land on its default workspace.
 */
export const load: PageLoad = async ({ url }) => {
	const workspace = url.searchParams.get("workspace");
	const session = url.searchParams.get("session");
	const run = url.searchParams.get("run");
	const view = url.searchParams.get("view");
	const doc = url.searchParams.get("doc");

	// Explicit `view=` always wins so the user can stay in prompts view
	// while a run is selected in the URL (toggling back to timeline
	// re-uses the run focus). For bare URLs, `run` implies a run-study
	// link and lands on timeline. Pre-fix: `run` clobbered an explicit
	// `view=prompts` on every navigation, which made the prompts
	// toggle revert immediately because +page.svelte's URL-sync goto
	// re-fires this load handler.
	ui.viewMode =
		view === "docs" ? "docs" :
		view === "prompts" ? "prompts" :
		view === "timeline" ? "timeline" :
		run ? "timeline" : "prompts";

	// Pin the docs page from the URL when it's present. Persists across
	// reloads via localStorage independently, but the URL always wins
	// so a shared link lands on the same page.
	if (doc) ui.docsActiveSlug = doc;

	if (!workspace) return {};

	let exists = true;
	try {
		exists = await workspaceStore.exists(workspace);
	} catch {
		// Fail open: if we can't reach the API, prefer hydrating the URL
		// over showing nothing. The inspector's stale-URL self-heal still
		// catches the rare case where the workspace really is gone.
		exists = true;
	}
	if (!exists) return {};

	ui.setWorkspace(workspace);
	if (session) ui.setSession(session);
	if (run) ui.setRun(run);
	return {};
};
