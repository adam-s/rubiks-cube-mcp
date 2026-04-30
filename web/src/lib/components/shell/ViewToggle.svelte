<script lang="ts">
	import { ui } from "$lib/stores/ui.svelte";
</script>

<div class="vt" role="tablist" aria-label="Center view">
	<button
		type="button"
		role="tab"
		class="vt-tab"
		class:on={ui.viewMode === "timeline"}
		aria-selected={ui.viewMode === "timeline"}
		tabindex={ui.viewMode === "timeline" ? 0 : -1}
		onclick={() => (ui.viewMode = "timeline")}
		onkeydown={(e) => {
			if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
				e.preventDefault();
				ui.toggleViewMode();
			}
		}}
		data-testid="view-toggle-timeline"
	>timeline</button>
	<button
		type="button"
		role="tab"
		class="vt-tab"
		class:on={ui.viewMode === "prompts"}
		aria-selected={ui.viewMode === "prompts"}
		tabindex={ui.viewMode === "prompts" ? 0 : -1}
		onclick={() => (ui.viewMode = "prompts")}
		onkeydown={(e) => {
			if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
				e.preventDefault();
				ui.toggleViewMode();
			}
		}}
		data-testid="view-toggle-prompts"
	>prompts</button>
	<button
		type="button"
		role="tab"
		class="vt-tab"
		class:on={ui.viewMode === "docs"}
		aria-selected={ui.viewMode === "docs"}
		tabindex={ui.viewMode === "docs" ? 0 : -1}
		onclick={() => (ui.viewMode = "docs")}
		onkeydown={(e) => {
			if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
				e.preventDefault();
				ui.toggleViewMode();
			}
		}}
		data-testid="view-toggle-docs"
	>docs</button>
</div>

<style>
	/* Same vocabulary as the launcher's mode-tabs (single | sweep) — kept
	   visually close so the user reads "view mode" the same way they read
	   "run mode": underlined active tab, monospace, no buttons-with-borders. */
	.vt {
		display: flex;
		gap: 0;
		border-bottom: 1px solid var(--border-soft);
		background: var(--surface-2);
		padding: 0 8px;
		flex: 0 0 auto;
	}
	.vt-tab {
		background: transparent;
		border: 0;
		color: var(--text-muted);
		font-size: 11px;
		font-family: "JetBrains Mono", ui-monospace, monospace;
		padding: 4px 10px;
		cursor: pointer;
		border-bottom: 1px solid transparent;
		margin-bottom: -1px;
	}
	.vt-tab:hover { color: var(--text-secondary); }
	.vt-tab.on {
		color: var(--text-primary);
		border-bottom-color: var(--accent);
	}
	.vt-tab:focus-visible {
		outline: 1px solid var(--accent);
		outline-offset: -1px;
	}
</style>
