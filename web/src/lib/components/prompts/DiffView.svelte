<script lang="ts">
	// Renders a line-level diff between two prompt bodies. Extracted from
	// VersionCompareDialog so the same renderer powers both the dialog
	// and the in-pane Diff tab in the new full-page prompts view.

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

<pre
	class="border-border bg-background overflow-auto rounded-md border p-2 font-mono text-[11px] leading-snug {maxHeightClass}"
	data-testid={testid}
>{#each ops as op, i (i)}{#if op.kind === "eq"}<span class="text-muted-foreground">{"  " + op.text}
</span>{:else if op.kind === "del"}<span class="text-destructive">{"- " + op.text}
</span>{:else}<span class="text-emerald-600 dark:text-emerald-400">{"+ " + op.text}
</span>{/if}{/each}</pre>
