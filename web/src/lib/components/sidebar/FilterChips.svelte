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
		<div class="dash-filter-group" aria-label="Status filters">
			<span class="dash-filter-label">status</span>
			<div class="dash-filter-chips">
				{#each STATUSES as s (s)}
					<button
						type="button"
						data-testid="chip-status-{s}"
						data-active={isActive("statuses", s) ? "true" : "false"}
						data-status={s}
						class="dash-filter-word"
						class:active={isActive("statuses", s)}
						aria-pressed={isActive("statuses", s)}
						onclick={() => toggle("statuses", s)}
					>{s}</button>
				{/each}
			</div>
		</div>
		<div class="dash-filter-group" aria-label="Provider filters">
			<span class="dash-filter-label">provider</span>
			<div class="dash-filter-chips">
				{#each PROVIDERS as p (p)}
					<button
						type="button"
						data-testid="chip-provider-{p}"
						data-active={isActive("providers", p) ? "true" : "false"}
						data-provider={p}
						class="dash-filter-word"
						class:active={isActive("providers", p)}
						aria-pressed={isActive("providers", p)}
						onclick={() => toggle("providers", p)}
					>{p}</button>
				{/each}
			</div>
		</div>
	</div>
