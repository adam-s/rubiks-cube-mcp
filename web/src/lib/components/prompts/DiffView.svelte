<script lang="ts">
	// Renders a line-level diff between two prompt bodies. Extracted from
	// VersionCompareDialog so the same renderer powers both the dialog
	// and the in-pane Diff tab in the new full-page prompts view.
	//
	// Visual idiom: a 2px colored bar in the left gutter encodes
	// add/delete/equal — the line content keeps its original color so
	// the prompt body remains copy-pasteable and legible. The previous
	// "- " / "+ " prefix + red/green text tint pulled the eye away from
	// the actual content. Lines soft-wrap with a hanging indent so long
	// content (URLs, model output) stays inside the panel.

	import { lineDiff } from "$lib/diff/lineDiff";

	interface Props {
		left: string;
		right: string;
		// Caller controls scroll height — the dialog used max-h-72; the
		// in-pane variant has more vertical room and uses a larger cap.
		maxHeightClass?: string;
		"data-testid"?: string;
	}

	let { left, right, maxHeightClass = "max-h-72", "data-testid": testid = "version-compare-diff" }: Props = $props();
	const ops = $derived(lineDiff(left, right));
</script>

<div
	class="diff border-border bg-background overflow-auto rounded-md border {maxHeightClass}"
	data-testid={testid}
>
	{#each ops as op, i (i)}
		<div class="diff-line" data-kind={op.kind}>
			<span class="diff-bar" aria-hidden="true"></span>
			<span class="diff-text">{op.text || " "}</span>
		</div>
	{/each}
</div>

<style>
	.diff {
		font-family: "JetBrains Mono", ui-monospace, monospace;
		font-size: 11px;
		line-height: 1.55;
		padding: 4px 0;
	}
	/* Each line: a fixed 8px gutter for the colored bar, then content
	   that soft-wraps. Continuation lines indent under the first
	   character of content (not under the gutter), so a wrapped del/add
	   line still reads as one logical row. */
	.diff-line {
		display: grid;
		grid-template-columns: 8px minmax(0, 1fr);
		column-gap: 6px;
		padding: 0 8px 0 0;
	}
	.diff-bar {
		display: block;
		width: 2px;
		justify-self: center;
		background: transparent;
	}
	.diff-line[data-kind="del"] .diff-bar { background: var(--status-error); }
	.diff-line[data-kind="add"] .diff-bar { background: var(--status-ok); }

	/* Faintly tint the row background so del/add are scannable in
	   peripheral vision without colorizing the text itself. Equal
	   rows stay on the panel surface. */
	.diff-line[data-kind="del"] { background: color-mix(in srgb, var(--status-error) 6%, transparent); }
	.diff-line[data-kind="add"] { background: color-mix(in srgb, var(--status-ok) 6%, transparent); }

	.diff-text {
		min-width: 0;
		color: var(--text-primary);
		white-space: pre-wrap;
		overflow-wrap: anywhere;
		word-break: break-word;
	}
	.diff-line[data-kind="eq"] .diff-text { color: var(--text-secondary); }
</style>
