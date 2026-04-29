<script lang="ts">
	// Single 24px pane-header strip above the prompts list, sharing the
	// timeline view's `.viewport-bar` / `.th` rhythm: mono 11px lowercase,
	// surface-2 fill, border-soft underline, fixed `var(--row-default)`
	// height. Carries the list's count + "+ new prompt" affordance so the
	// prompts view has exactly one strip below the TopBar — same as each
	// timeline pane.

	interface Props {
		count: number;
		actionLabel: string;
		onAction: () => void;
	}
	let { count, actionLabel, onAction }: Props = $props();

	const countLabel = $derived(`${count} prompt${count === 1 ? "" : "s"}`);
</script>

<div class="psb" data-testid="prompt-search-bar">
	<span class="psb-count" data-testid="prompt-list-header">{countLabel}</span>
	<button
		type="button"
		class="dash-pane-action"
		onclick={onAction}
		data-testid="prompt-list-new"
	>{actionLabel}</button>
</div>

<style>
	.psb {
		flex: 0 0 auto;
		display: flex;
		flex-direction: row;
		align-items: center;
		justify-content: space-between;
		gap: 8px;
		height: var(--row-default);
		padding: 0 8px;
		font-family: var(--font-mono);
		font-size: 11px;
		color: var(--text-secondary);
		border-bottom: 1px solid var(--border-soft);
		background: var(--surface-2);
		min-width: 0;
		overflow: hidden;
	}
	.psb-count { flex: 0 0 auto; color: var(--text-secondary); font-weight: 500; }
</style>
