<script lang="ts">
	// Visual container for a row in any sidebar list (prompts, versions,
	// runs). Owns the only details that should never differ between
	// these lists: row height, rail (2px left edge that lights up when
	// active), hover bg, active bg, focus-ring offset.
	//
	// Caller composes the row's interior — typically a clickable body
	// element followed by an optional action area on the right. Two
	// snippets:
	//   • children — the row's body (clickable element + content).
	//   • action   — optional trailing button(s); the body ends here so
	//                actions can sit at the right edge without being
	//                inside the body's click target.
	import type { Snippet } from "svelte";

	interface Props {
		active?: boolean;
		// data-* hooks for tests / probes; pass-through to the row container.
		testid?: string;
		dataAttrs?: Record<string, string | boolean | number | undefined>;
		children: Snippet;
		action?: Snippet;
	}
	let { active = false, testid, dataAttrs = {}, children, action }: Props = $props();
</script>

<li class="lr-li">
	<div
		class="lr"
		class:active
		data-testid={testid || undefined}
		data-active={active ? "true" : "false"}
		{...Object.fromEntries(
			Object.entries(dataAttrs).map(([k, v]) => [`data-${k}`, v === undefined ? undefined : String(v)]),
		)}
	>
		<span class="lr-rail" aria-hidden="true"></span>
		{@render children()}
		{#if action}{@render action()}{/if}
	</div>
</li>

<style>
	.lr-li { list-style: none; }
	.lr {
		display: flex;
		align-items: stretch;
		min-height: 28px;
		position: relative;
		transition: background 80ms ease-out;
	}
	.lr:hover { background: var(--surface-2); }
	.lr.active { background: var(--accent-soft); }
	.lr-rail {
		flex: 0 0 2px;
		width: 2px;
		align-self: stretch;
		min-height: 22px;
		background: transparent;
		border-radius: 0 1px 1px 0;
	}
	.lr.active .lr-rail { background: var(--accent); }
</style>
