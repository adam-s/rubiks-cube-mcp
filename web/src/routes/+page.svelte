<script lang="ts">
	import { ui } from "$lib/stores/ui.svelte";
	import Shell from "$lib/components/shell/Shell.svelte";
	import { goto } from "$app/navigation";
	import { page } from "$app/state";
	import { log } from "$lib/debug";

	log("Page.init", "+page.svelte script ran");

	let urlSyncing = $state(false);

	$effect(() => {
		const p = ui.selectedWorkspaceId;
		const s = ui.selectedSessionId;
		const r = ui.selectedRunId;
		const v = ui.viewMode;
		if (urlSyncing) return;
		const params = new URLSearchParams(page.url.search);
		if (p) params.set("workspace", p); else params.delete("workspace");
		if (s) params.set("session", s); else params.delete("session");
		if (r) params.set("run", r); else params.delete("run");
		// Always serialize the current viewMode to the URL when a run is
		// in focus, so a `goto` round-trip doesn't lose the user's choice.
		// Pre-fix: only `view=timeline` was written; switching to prompts
		// while a run was focused dropped `view=`, and the load handler
		// re-asserted timeline because `run` was present.
		if (v === "timeline") params.set("view", "timeline");
		else if (r) params.set("view", "prompts");
		else params.delete("view");
		const qs = params.toString();
		const target = qs ? `/?${qs}` : "/";
		if (page.url.pathname + page.url.search !== target) {
			goto(target, { replaceState: true, keepFocus: true, noScroll: true });
		}
	});
</script>

<Shell />
