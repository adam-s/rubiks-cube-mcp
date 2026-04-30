<script lang="ts">
	import { marked } from "marked";
	import type { DocPage } from "./docs";

	interface Props {
		page: DocPage;
	}
	let { page }: Props = $props();

	// `marked` mutates internal state, so configure once per render rather
	// than at module load. Cheap; keeps render predictable.
	const html = $derived.by(() => {
		marked.setOptions({
			gfm: true,
			breaks: false,
			pedantic: false,
		});
		return marked.parse(page.body) as string;
	});
</script>

<article class="doc-page" data-testid="doc-page" data-slug={page.slug}>
	<div class="doc-meta">{page.path}</div>
	{@html html}
</article>

<style>
	.doc-page {
		flex: 1 1 auto;
		min-height: 0;
		overflow: auto;
		padding: 24px 32px 64px;
		background: var(--surface-1);
		color: var(--text-primary);
		font-family: var(--font-sans, ui-sans-serif, system-ui, -apple-system, sans-serif);
		line-height: 1.6;
	}
	.doc-meta {
		font-family: var(--font-mono, "JetBrains Mono", ui-monospace, monospace);
		font-size: 11px;
		color: var(--text-muted);
		margin-bottom: 16px;
		opacity: 0.7;
	}
	.doc-page :global(h1) {
		font-size: 22px;
		font-weight: 600;
		margin: 0 0 12px;
		color: var(--text-primary);
		letter-spacing: -0.01em;
	}
	.doc-page :global(h2) {
		font-size: 16px;
		font-weight: 600;
		margin: 28px 0 8px;
		color: var(--text-primary);
		padding-top: 12px;
		border-top: 1px solid var(--border-soft);
	}
	.doc-page :global(h3) {
		font-size: 13px;
		font-weight: 600;
		margin: 18px 0 6px;
		color: var(--text-primary);
		text-transform: uppercase;
		letter-spacing: 0.04em;
	}
	.doc-page :global(p) {
		font-size: 13.5px;
		margin: 0 0 12px;
		color: var(--text-primary);
		max-width: 76ch;
	}
	.doc-page :global(li) {
		font-size: 13.5px;
		color: var(--text-primary);
		max-width: 76ch;
	}
	.doc-page :global(ul),
	.doc-page :global(ol) {
		margin: 0 0 12px;
		padding-left: 22px;
	}
	.doc-page :global(a) {
		color: var(--accent, #4aa3ff);
		text-decoration: none;
		border-bottom: 1px dotted color-mix(in srgb, var(--accent, #4aa3ff) 60%, transparent);
	}
	.doc-page :global(a:hover) {
		border-bottom-style: solid;
	}
	.doc-page :global(strong) { color: var(--text-primary); font-weight: 600; }
	.doc-page :global(em) { color: var(--text-secondary); }
	.doc-page :global(hr) {
		border: 0;
		border-top: 1px solid var(--border-soft);
		margin: 28px 0;
	}
	.doc-page :global(blockquote) {
		border-left: 2px solid var(--accent, #4aa3ff);
		padding: 4px 0 4px 14px;
		margin: 0 0 12px;
		color: var(--text-secondary);
		font-style: italic;
	}
	/* Inline code + code blocks: monospace, with the cube ASCII grids
	   getting subtle separation from prose. The `language-cube` hint we
	   use in algorithm diagrams is rendered identically to a generic
	   code fence — no shiki yet. */
	.doc-page :global(code) {
		font-family: var(--font-mono, "JetBrains Mono", ui-monospace, monospace);
		font-size: 11.5px;
		background: var(--surface-2);
		padding: 1px 4px;
		border-radius: 3px;
		color: var(--text-primary);
	}
	.doc-page :global(pre) {
		font-family: var(--font-mono, "JetBrains Mono", ui-monospace, monospace);
		font-size: 11.5px;
		line-height: 1.5;
		background: var(--surface-0, var(--surface-2));
		border: 1px solid var(--border-soft);
		border-radius: 4px;
		padding: 10px 12px;
		overflow-x: auto;
		margin: 0 0 14px;
	}
	.doc-page :global(pre code) {
		background: transparent;
		padding: 0;
		font-size: inherit;
		color: var(--text-primary);
	}
	.doc-page :global(table) {
		border-collapse: collapse;
		font-size: 12px;
		margin: 0 0 16px;
		width: auto;
	}
	.doc-page :global(th),
	.doc-page :global(td) {
		border: 1px solid var(--border-soft);
		padding: 4px 10px;
		text-align: left;
		color: var(--text-primary);
	}
	.doc-page :global(th) {
		background: var(--surface-2);
		color: var(--text-secondary);
		font-weight: 600;
		font-size: 11px;
		text-transform: uppercase;
		letter-spacing: 0.04em;
	}
</style>
