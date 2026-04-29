<script lang="ts">
	// Thin alias kept for callers that already import this path. New code
	// should import HeaderBar directly from $lib/components/ui/header-bar.
	import { HeaderBar } from "$lib/components/ui/header-bar";

	interface Props {
		crumbs: string[];
		actionLabel?: string;
		onAction?: () => void;
		testid?: string;
		actionTestid?: string;
	}
	let { crumbs, actionLabel, onAction, testid, actionTestid }: Props = $props();
</script>

<HeaderBar {crumbs} {actionLabel} {onAction} {testid} {actionTestid} />
