<script lang="ts">
	import { ui } from "$lib/stores/ui.svelte";
	import { Plus } from "lucide-svelte";
	import { log } from "$lib/debug";
</script>

<button
	type="button"
	onclick={() => {
		log("LaunchButton.click", "clicked", () => ({ before: ui.launchDialogOpen }));
		ui.launchDialogOpen = true;
		log("LaunchButton.click", "set true", () => ({ after: ui.launchDialogOpen }));
	}}
	data-testid="launch-button"
	class="lb"
>
	<Plus class="h-3 w-3" />
	<span>New run</span>
</button>

<style>
	.lb {
		display: flex;
		align-items: center;
		gap: 6px;
		width: 100%;
		height: 24px;
		padding: 0 8px;
		background: var(--surface-2);
		border: 0;
		border-bottom: 1px solid var(--border-soft);
		color: var(--text-secondary);
		font-size: 11.5px;
		text-align: left;
		cursor: pointer;
		transition: background 80ms ease-out;
	}
	.lb:hover { background: var(--surface-3); color: var(--text-primary); }
</style>
