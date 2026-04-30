<script lang="ts">
	// Right pane wrapper for any selected slot. Mounts a PaneHeader
	// (28px crumb + optional action) + optional TabStrip + scrollable
	// content area. Matches the rest of the PromptsView column rhythm
	// so the dialog reads as a mini PromptsView slice.
	import { HeaderBar } from "$lib/components/ui/header-bar";
	import { TabStrip, type Tab } from "$lib/components/ui/tab-strip";
	import type { Snippet } from "svelte";

	interface Props {
		crumbs: string[];
		actionLabel?: string;
		onAction?: () => void;
		actionTestid?: string;
		tabs?: Tab[];
		activeTabId?: string;
		onTabSelect?: (id: string) => void;
		testid?: string;
		children: Snippet;
	}
	let {
		crumbs,
		actionLabel,
		onAction,
		actionTestid,
		tabs,
		activeTabId,
		onTabSelect,
		testid,
		children,
	}: Props = $props();
</script>

<div class="pane" data-testid={testid}>
	<HeaderBar {crumbs} {actionLabel} {onAction} {actionTestid} />
	{#if tabs && activeTabId !== undefined && onTabSelect}
		<TabStrip {tabs} activeId={activeTabId} onSelect={onTabSelect} flex="auto" />
	{/if}
	<div class="body">
		{@render children()}
	</div>
</div>

<style>
	.pane {
		flex: 1 1 auto;
		display: flex;
		flex-direction: column;
		min-width: 0;
		min-height: 0;
		background: var(--surface-1);
	}
	.body {
		flex: 1 1 auto;
		min-height: 0;
		overflow-y: auto;
		padding: 12px 14px;
	}
</style>
