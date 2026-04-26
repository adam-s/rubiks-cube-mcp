<script lang="ts">
	import { ui, type SidebarFilters } from "$lib/stores/ui.svelte";
	import { goto } from "$app/navigation";
	import { page } from "$app/state";

	const STATUSES = ["live", "solved", "error", "cancelled", "abandoned"];
	const PROVIDERS = ["openai", "claude_code", "fake"];

	function isActive(group: keyof SidebarFilters, v: string): boolean {
		return ui.sidebarFilters[group].has(v);
	}

	function syncUrl() {
		try {
			const params = new URLSearchParams(page.url.search);
			params.delete("status");
			params.delete("provider");
			for (const s of ui.sidebarFilters.statuses) params.append("status", s);
			for (const p of ui.sidebarFilters.providers) params.append("provider", p);
			const qs = params.toString();
			const target = qs ? `${page.url.pathname}?${qs}` : page.url.pathname;
			void goto(target, { replaceState: true, keepFocus: true, noScroll: true }).catch(() => {});
		} catch {
			/* page may be unavailable in tests */
		}
	}

	function toggle(group: keyof SidebarFilters, v: string) {
		ui.toggleSidebarFilter(group, v);
		syncUrl();
	}
</script>

<div class="dash-filter-row" data-testid="filter-chips">
	{#each STATUSES as s, i (s)}
		<button
			type="button"
			data-testid="chip-status-{s}"
			data-active={isActive("statuses", s) ? "true" : "false"}
			class="dash-filter-word"
			class:active={isActive("statuses", s)}
			onclick={() => toggle("statuses", s)}
		>{s}</button>{#if i < STATUSES.length - 1}<span class="dash-filter-sep"> </span>{/if}
	{/each}
	<span class="dash-filter-gap"> </span>
	{#each PROVIDERS as p, i (p)}
		<button
			type="button"
			data-testid="chip-provider-{p}"
			data-active={isActive("providers", p) ? "true" : "false"}
			class="dash-filter-word"
			class:active={isActive("providers", p)}
			onclick={() => toggle("providers", p)}
		>{p}</button>{#if i < PROVIDERS.length - 1}<span class="dash-filter-sep"> </span>{/if}
	{/each}
</div>
