<script lang="ts">
	import { GROUPS, pagesByGroup, type DocPage, type DocGroup } from "./docs";

	interface Props {
		activeSlug: string;
		onPick: (slug: string) => void;
	}
	let { activeSlug, onPick }: Props = $props();

	const grouped = $derived(pagesByGroup());
</script>

<nav class="toc" aria-label="Documentation">
	{#each GROUPS as g (g.id)}
		{@const pages = grouped.get(g.id) ?? []}
		{#if pages.length > 0}
			<section class="grp">
				<header class="grp-h">
					<span class="grp-l">{g.label}</span>
					<span class="grp-d">{g.description}</span>
				</header>
				<ul class="links">
					{#each pages as p (p.slug)}
						<li>
							<button
								type="button"
								class="lnk"
								class:on={p.slug === activeSlug}
								onclick={() => onPick(p.slug)}
								data-slug={p.slug}
								data-testid="doc-toc-link"
							>
								<span class="lnk-t">{p.title}</span>
								<span class="lnk-p">{p.path}</span>
							</button>
						</li>
					{/each}
				</ul>
			</section>
		{/if}
	{/each}
</nav>

<style>
	.toc {
		flex: 0 0 auto;
		width: 280px;
		min-width: 220px;
		max-width: 320px;
		overflow-y: auto;
		background: var(--surface-2);
		border-right: 1px solid var(--border-soft);
		padding: 8px 0 24px;
		font-family: var(--font-mono, "JetBrains Mono", ui-monospace, monospace);
	}
	.grp {
		padding: 4px 0 8px;
	}
	.grp-h {
		display: flex;
		flex-direction: column;
		gap: 2px;
		padding: 8px 12px 4px;
	}
	.grp-l {
		font-size: 10.5px;
		font-weight: 600;
		text-transform: uppercase;
		letter-spacing: 0.06em;
		color: var(--text-secondary);
	}
	.grp-d {
		font-size: 10px;
		color: var(--text-muted);
	}
	.links {
		list-style: none;
		margin: 0;
		padding: 0;
	}
	.lnk {
		width: 100%;
		display: flex;
		flex-direction: column;
		gap: 1px;
		padding: 4px 12px;
		background: transparent;
		border: 0;
		border-left: 2px solid transparent;
		text-align: left;
		cursor: pointer;
		color: var(--text-secondary);
	}
	.lnk:hover {
		background: var(--surface-3, rgba(255,255,255,0.04));
		color: var(--text-primary);
	}
	.lnk.on {
		background: var(--surface-3, rgba(255,255,255,0.06));
		border-left-color: var(--accent, #4aa3ff);
		color: var(--text-primary);
	}
	.lnk-t {
		font-size: 11.5px;
		color: var(--text-primary);
	}
	.lnk-p {
		font-size: 9.5px;
		color: var(--text-muted);
		opacity: 0.85;
	}
	.lnk:focus-visible {
		outline: 1px solid var(--accent, #4aa3ff);
		outline-offset: -1px;
	}
</style>
