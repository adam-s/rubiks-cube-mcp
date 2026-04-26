import type { PageLoad } from "./$types";
import { ui } from "$lib/stores/ui.svelte";

export const ssr = false;
export const prerender = false;

export const load: PageLoad = ({ url }) => {
	const workspace = url.searchParams.get("workspace");
	const session = url.searchParams.get("session");
	const run = url.searchParams.get("run");
	if (workspace) ui.selectedWorkspaceId = workspace;
	if (session) ui.selectedSessionId = session;
	if (run) ui.selectedRunId = run;
	return {};
};
