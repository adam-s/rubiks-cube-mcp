<script lang="ts">
	// Single primitive for every tab-row strip in the app. Same height /
	// fill / typography as HeaderBar so panes can stack a HeaderBar over a
	// TabStrip without any per-pane "make these match" math.
	//   • height         = var(--pane-header)         // 28px
	//   • bg             = var(--surface-2)
	//   • underline      = 1px var(--border-soft)
	//   • active tab     = accent underline + text-primary
	//   • disabled tab   = text-muted at 0.5 opacity, not-allowed cursor
	//
	// Replaces the previous siblings: .dash-tabs (Sidebar), .vd-tabs
	// (VersionDetail). Either equal-flex tabs (Sidebar's two-of-two) or
	// auto-width left-aligned tabs (VersionDetail's three-with-counts) —
	// pick via the `flex` prop.

	export interface Tab {
		id: string;
		label: string;
		count?: number;        // appended as " (n)" in muted color
		disabled?: boolean;
		testid?: string;       // applied to the tab <button>
	}

	interface Props {
		tabs: Tab[];
		activeId: string;
		onSelect: (id: string) => void;
		// "equal" stretches each tab to flex:1 (Sidebar Runs/Library).
		// "auto" gives each tab natural width (VersionDetail Body/Runs/Diff).
		flex?: "equal" | "auto";
		ariaLabel?: string;
		testid?: string;
	}
	let { tabs, activeId, onSelect, flex = "auto", ariaLabel, testid }: Props = $props();

	function clickTab(t: Tab) {
		if (t.disabled) return;
		onSelect(t.id);
	}
</script>

<div
	class="ts"
	class:flex-equal={flex === "equal"}
	role="tablist"
	aria-label={ariaLabel}
	data-testid={testid || undefined}
>
	{#each tabs as t (t.id)}
		<button
			type="button"
			role="tab"
			class="ts-tab"
			class:active={activeId === t.id}
			aria-selected={activeId === t.id}
			aria-disabled={t.disabled || false}
			disabled={t.disabled || false}
			data-testid={t.testid || undefined}
			onclick={() => clickTab(t)}
		>
			{t.label}{#if typeof t.count === "number"} <span class="ts-count">({t.count})</span>{/if}
		</button>
	{/each}
</div>

<style>
	.ts {
		flex: 0 0 auto;
		display: flex;
		height: var(--pane-header);
		border-bottom: 1px solid var(--border-soft);
		background: var(--surface-2);
		font-family: var(--font-mono);
		font-size: 11px;
	}
	.ts-tab {
		flex: 0 0 auto;
		height: 100%;
		box-sizing: border-box;
		padding: 0 14px;
		background: transparent;
		border: 0;
		border-bottom: 2px solid transparent;
		color: var(--text-muted);
		text-transform: lowercase;
		letter-spacing: 0;
		cursor: pointer;
		transition: color var(--motion-snap) var(--ease-out), border-color var(--motion-snap) var(--ease-out);
	}
	.ts.flex-equal .ts-tab { flex: 1; padding: 0 12px; }
	.ts-tab:hover:not([disabled]):not([aria-disabled="true"]) { color: var(--text-secondary); }
	.ts-tab.active {
		color: var(--text-primary);
		border-bottom-color: var(--accent);
		font-weight: 500;
	}
	.ts-tab[disabled],
	.ts-tab[aria-disabled="true"] {
		color: var(--text-muted);
		opacity: 0.5;
		cursor: not-allowed;
	}
	.ts-count { color: var(--text-muted); margin-left: 2px; }
</style>
