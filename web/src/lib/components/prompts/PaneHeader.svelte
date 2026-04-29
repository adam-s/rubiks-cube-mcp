<script lang="ts">
	// Shared header for the three prompts-view panes (Prompts, Versions,
	// Detail). Same shape across all three so the visual treatment can't
	// drift: scope breadcrumb left, "+ new <noun>" ghost button right.

	interface Props {
		crumbs: string[];
		// Optional so a strip can render with no action (e.g. version
		// list / detail when no prompt is selected — same shell, no
		// "+ new" affordance).
		actionLabel?: string;
		onAction?: () => void;
		testid?: string;
		actionTestid?: string;
	}
	let { crumbs, actionLabel, onAction, testid, actionTestid }: Props = $props();

	// Pre-flatten into [{kind:"crumb"|"sep", text}] so the template's #each has
	// a single homogeneous list. The conditional-separator-inside-each pattern
	// triggers a happy-dom Svelte-5 quirk during testing-library teardown
	// (`__t` null on text-node tracker); flattening sidesteps it.
	const items = $derived.by<{ kind: "crumb" | "sep"; text: string; key: string }[]>(() => {
		const out: { kind: "crumb" | "sep"; text: string; key: string }[] = [];
		crumbs.forEach((c, i) => {
			if (i > 0) out.push({ kind: "sep", text: "›", key: `s${i}` });
			out.push({ kind: "crumb", text: c, key: `c${i}` });
		});
		return out;
	});
</script>

<div class="ph" data-testid={testid || undefined}>
	<div class="ph-crumbs">
		{#each items as it (it.key)}
			{#if it.kind === "sep"}
				<span class="ph-sep">{it.text}</span>
			{:else}
				<span class="ph-crumb truncate">{it.text}</span>
			{/if}
		{/each}
	</div>
	{#if actionLabel && onAction}
		<button
			type="button"
			class="dash-pane-action"
			onclick={onAction}
			data-testid={actionTestid || undefined}
		>{actionLabel}</button>
	{/if}
</div>

<style>
	.ph {
		flex: 0 0 auto;
		display: flex;
		align-items: center;
		gap: 8px;
		height: var(--row-default);
		padding: 0 8px;
		font-family: var(--font-mono);
		font-size: 11px;
		color: var(--text-secondary);
		border-bottom: 1px solid var(--border-soft);
		background: var(--surface-2);
		min-width: 0;
	}
	.ph-crumbs {
		display: flex;
		align-items: center;
		gap: 6px;
		flex: 1 1 auto;
		min-width: 0;
	}
	.ph-crumb { color: var(--text-secondary); font-weight: 500; }
	.ph-sep { color: var(--text-muted); }
	.truncate { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
</style>
