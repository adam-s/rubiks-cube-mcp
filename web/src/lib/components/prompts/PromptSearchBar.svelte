<script lang="ts">
	// Pane-header strip above the prompts list. Built on the shared
	// HeaderBar primitive so it carries the same height / fill / typography
	// rhythm as every other strip in the app.

	import { HeaderBar } from "$lib/components/ui/header-bar";

	interface Props {
		count: number;
		actionLabel: string;
		onAction: () => void;
	}
	let { count, actionLabel, onAction }: Props = $props();

	const countLabel = $derived(`${count} prompt${count === 1 ? "" : "s"}`);
</script>

<HeaderBar
	label={countLabel}
	{actionLabel}
	{onAction}
	testid="prompt-search-bar"
	labelTestid="prompt-list-header"
	actionTestid="prompt-list-new"
/>
