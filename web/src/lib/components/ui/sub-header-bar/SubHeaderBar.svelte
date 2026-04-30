<script lang="ts">
	// Secondary strip rendered below a HeaderBar to match the
	// VersionDetail pane's HeaderBar+TabStrip rhythm. Same height,
	// surface tone, and bottom border as TabStrip — but instead of
	// rendering tabs, it slots arbitrary content (or stays empty as
	// a placeholder, preserving the visual cadence even when the
	// column has nothing to show yet).
	//
	// Use: under HeaderBar in any pane that wants the two-strip
	// header rhythm. Pass `label` and/or `actionLabel`+`onAction`
	// for the common "left text, right ghost button" shape; pass
	// children via the default snippet for fully custom content.
	//   • height          = var(--pane-header)        // 28px
	//   • bg              = var(--surface-2)
	//   • underline       = 1px var(--border-soft)
	//   • typography      = mono 11px lowercase, var(--text-muted)
	//
	// Rendered EVEN when empty so columns line up vertically with
	// their neighbours' subheaders.

	import type { Snippet } from "svelte";

	interface Props {
		label?: string;
		actionLabel?: string;
		onAction?: () => void;
		testid?: string;
		actionTestid?: string;
		labelTestid?: string;
		children?: Snippet;
	}
	let {
		label,
		actionLabel,
		onAction,
		testid,
		actionTestid,
		labelTestid,
		children,
	}: Props = $props();
</script>

<div class="shb" data-testid={testid || undefined}>
	{#if children}
		{@render children()}
	{:else}
		<span class="shb-left">
			{#if label}
				<span class="shb-label" data-testid={labelTestid || undefined}>{label}</span>
			{/if}
		</span>
		{#if actionLabel && onAction}
			<button
				type="button"
				class="shb-action"
				onclick={onAction}
				data-testid={actionTestid || undefined}
			>{actionLabel}</button>
		{/if}
	{/if}
</div>

<style>
	.shb {
		flex: 0 0 auto;
		display: flex;
		align-items: center;
		gap: 8px;
		height: var(--pane-header);
		padding: 0 8px;
		font-family: var(--font-mono);
		font-size: 11px;
		color: var(--text-muted);
		border-bottom: 1px solid var(--border-soft);
		background: var(--surface-2);
		min-width: 0;
	}
	.shb-left {
		display: flex;
		align-items: center;
		gap: 6px;
		flex: 1 1 auto;
		min-width: 0;
		text-transform: lowercase;
		letter-spacing: 0.02em;
	}
	.shb-label { color: var(--text-muted); }
	.shb-action {
		flex: 0 0 auto;
		height: 18px;
		padding: 0 8px;
		font: inherit;
		color: var(--text-secondary);
		background: transparent;
		border: 1px solid var(--border-soft);
		border-radius: 3px;
		cursor: pointer;
		text-transform: lowercase;
		letter-spacing: 0.04em;
		transition: color 80ms ease-out, border-color 80ms ease-out;
	}
	.shb-action:hover {
		color: var(--accent);
		border-color: var(--accent);
	}
</style>
