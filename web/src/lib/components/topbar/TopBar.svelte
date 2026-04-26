<script lang="ts">
	import type { RunEvent } from "$lib/api";
	import type { SocketStatus } from "$lib/realtime/socket.svelte";
	import { ui } from "$lib/stores/ui.svelte";
	import { cn } from "$lib/utils";
	import { Menu } from "lucide-svelte";

	interface Props {
		events: RunEvent[];
		status: SocketStatus;
	}
	let { events, status }: Props = $props();

	const dotClass = $derived(
		status === "live"
			? "bg-green-500"
			: status === "connecting" || status === "reconnecting"
				? "bg-yellow-500"
				: "bg-red-500"
	);

	const runLabel = $derived.by(() => {
		const id = ui.selectedRunId;
		if (!id) return null;
		const seen = new Set<string>();
		let idx = 0;
		for (const e of events) {
			const r = e.run_id ?? "";
			if (!r || seen.has(r)) continue;
			seen.add(r);
			idx++;
			if (r === id) return `run ${idx}`;
		}
		return `run …${id.slice(0, 6)}`;
	});
</script>

<div
	class="bg-card flex items-center gap-1.5 border-b px-3 py-2 text-sm"
	data-testid="top-bar"
	title={ui.selectedSessionId ?? ""}
>
	<button
		type="button"
		aria-label="Open navigation"
		onclick={() => (ui.mobileNavOpen = true)}
		class="text-foreground -ml-1 mr-1 lg:hidden"
	>
		<Menu class="h-5 w-5" />
	</button>
	<span class="font-medium">{ui.selectedWorkspaceId ?? "—"}</span>
	{#if runLabel}
		<span class="text-muted-foreground">›</span>
		<span class="font-mono text-xs">{runLabel}</span>
	{/if}
	<span class="ml-auto flex items-center gap-2">
		{#if ui.selectedEventId}
			<button
				type="button"
				onclick={() => (ui.selectedEventId = null)}
				class="text-muted-foreground hover:text-foreground text-[10px] uppercase tracking-wider"
			>
				follow live · esc
			</button>
		{/if}
		<span
			class={cn("inline-block h-2 w-2 rounded-full", dotClass)}
			title={status}
			data-testid="conn-dot"
		></span>
	</span>
</div>
