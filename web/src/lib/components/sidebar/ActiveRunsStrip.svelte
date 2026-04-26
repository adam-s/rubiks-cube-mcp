<script lang="ts">
	import { ui } from "$lib/stores/ui.svelte";
	import { runStore } from "$lib/assets/RunStore";
	import { X } from "lucide-svelte";

	const items = $derived(Array.from(ui.activeRuns.values()));

	async function onCancel(run_id: string) {
		try {
			await runStore.cancel(run_id);
		} catch {
			/* ignore */
		}
	}
</script>

{#if items.length > 0}
	<div class="border-b px-2 py-2" data-testid="active-runs-strip">
		<div class="text-muted-foreground mb-1 text-[10px] uppercase tracking-wide">
			active ({items.length})
		</div>
		<div class="flex flex-col gap-1">
			{#each items as a (a.run_id)}
				<div class="flex items-center gap-1 text-xs">
					<span class="inline-block h-1.5 w-1.5 animate-pulse rounded-full bg-green-500"></span>
					<span class="truncate font-mono text-[10px]">…{a.run_id.slice(-8)}</span>
					<button
						type="button"
						class="text-muted-foreground hover:text-destructive ml-auto"
						aria-label="Cancel run"
						onclick={() => onCancel(a.run_id)}
					>
						<X class="h-3 w-3" />
					</button>
				</div>
			{/each}
		</div>
	</div>
{/if}
