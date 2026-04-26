<script lang="ts">
	import { ui } from "$lib/stores/ui.svelte";
	import { Plus } from "lucide-svelte";
</script>

<button
	type="button"
	onclick={() => (ui.launchDialogOpen = true)}
	data-testid="launch-button"
	class="border-border hover:bg-accent flex w-full items-center justify-center gap-1.5 rounded-md border px-2 py-1.5 text-xs font-medium"
>
	<Plus class="h-3.5 w-3.5" />
	New run
</button>
