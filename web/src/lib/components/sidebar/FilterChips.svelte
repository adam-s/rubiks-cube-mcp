<script lang="ts">
	import { ui, type SidebarFilters } from "$lib/stores/ui.svelte";
	import { goto } from "$app/navigation";
	import { page } from "$app/state";
	import { cn } from "$lib/utils";

	const STATUSES = ["live", "solved", "error", "cancelled", "abandoned"];
	const PROVIDERS = ["openai", "claude_code", "fake"];

	function chipActive(group: keyof SidebarFilters, v: string): boolean {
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

<div class="flex flex-wrap gap-1 px-2 pb-1.5" data-testid="filter-chips">
	{#each STATUSES as s (s)}
		<button
			type="button"
			data-testid="chip-status-{s}"
			data-active={chipActive("statuses", s) ? "true" : "false"}
			onclick={() => toggle("statuses", s)}
			class={cn(
				"rounded-full border px-2 py-0.5 text-[10px] uppercase tracking-wide",
				chipActive("statuses", s)
					? "border-primary bg-primary text-primary-foreground"
					: "border-border text-muted-foreground hover:bg-accent"
			)}
		>{s}</button>
	{/each}
	{#each PROVIDERS as p (p)}
		<button
			type="button"
			data-testid="chip-provider-{p}"
			data-active={chipActive("providers", p) ? "true" : "false"}
			onclick={() => toggle("providers", p)}
			class={cn(
				"rounded-full border px-2 py-0.5 text-[10px] uppercase tracking-wide font-mono",
				chipActive("providers", p)
					? "border-primary bg-primary text-primary-foreground"
					: "border-border text-muted-foreground hover:bg-accent"
			)}
		>{p}</button>
	{/each}
</div>
