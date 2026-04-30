<script lang="ts">
	import { ui } from "$lib/stores/ui.svelte";
	import { HeaderBar } from "$lib/components/ui/header-bar";
	import DocsTOC from "./DocsTOC.svelte";
	import DocPage from "./DocPage.svelte";
	import { defaultSlug, getPage, listPages } from "./docs";

	const fallback = $derived(defaultSlug());
	const activeSlug = $derived(ui.docsActiveSlug ?? fallback);
	const page = $derived(getPage(activeSlug));
	const total = $derived(listPages().length);

	function pick(slug: string) {
		ui.docsActiveSlug = slug;
	}
</script>

<section class="docs-view" data-testid="docs-view">
	<HeaderBar
		crumbs={["docs", page?.group ?? "", page?.title ?? activeSlug]}
		trailing={`${total} pages`}
		trailingTone="muted"
		testid="docs-header"
	/>
	<div class="body">
		<DocsTOC {activeSlug} onPick={pick} />
		{#if page}
			<DocPage {page} />
		{:else}
			<div class="empty">
				<div>No doc selected.</div>
				<div class="hint">Pick a page from the table of contents.</div>
			</div>
		{/if}
	</div>
</section>

<style>
	.docs-view {
		flex: 1 1 auto;
		min-height: 0;
		display: flex;
		flex-direction: column;
		overflow: hidden;
		background: var(--surface-1);
	}
	.body {
		flex: 1 1 auto;
		min-height: 0;
		display: flex;
		overflow: hidden;
	}
	.empty {
		flex: 1 1 auto;
		display: flex;
		flex-direction: column;
		align-items: center;
		justify-content: center;
		gap: 6px;
		color: var(--text-secondary);
		font-family: var(--font-mono, "JetBrains Mono", ui-monospace, monospace);
		font-size: 12px;
	}
	.hint {
		color: var(--text-muted);
		font-size: 11px;
	}
</style>
