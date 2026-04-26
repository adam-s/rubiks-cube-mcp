<script lang="ts">
	import type { RunEvent } from "$lib/api";
	import { ui } from "$lib/stores/ui.svelte";
	import { eventKey } from "$lib/events";
	import RunInspector from "./RunInspector.svelte";
	import EventInspector from "./EventInspector.svelte";

	interface Props {
		events: RunEvent[];
	}
	let { events }: Props = $props();

	const focused = $derived(ui.focused);
	const focusedEvent = $derived.by(() => {
		if (focused?.kind !== "event") return null;
		return events.find((e) => eventKey(e) === focused.id) ?? null;
	});

	// eslint-disable-next-line @typescript-eslint/no-explicit-any
	let PromptInspector = $state<any>(null);
	// eslint-disable-next-line @typescript-eslint/no-explicit-any
	let AgentInspector = $state<any>(null);

	$effect(() => {
		if (focused?.kind === "prompt" && !PromptInspector) {
			import("./PromptInspector.svelte").then((m) => (PromptInspector = m.default));
		}
		if (focused?.kind === "agent" && !AgentInspector) {
			import("./AgentInspector.svelte").then((m) => (AgentInspector = m.default));
		}
	});
</script>

<aside
	class="bg-card flex h-full w-[340px] shrink-0 flex-col border-l overflow-y-auto"
	data-testid="inspector"
>
	<div class="border-b px-3 py-2 text-xs uppercase tracking-wide text-muted-foreground">
		Inspector
	</div>
	{#if !focused}
		<div class="text-muted-foreground p-3 text-xs" data-testid="inspector-empty">
			Select a run or event.
		</div>
	{:else if focused.kind === "run"}
		<RunInspector
			run_id={focused.id}
			project={focused.project ?? ui.selectedProjectId ?? ""}
			session_id={focused.session_id ?? ui.selectedSessionId ?? ""}
		/>
	{:else if focused.kind === "event"}
		<EventInspector event={focusedEvent} />
	{:else if focused.kind === "prompt"}
		{#if PromptInspector}
			<PromptInspector prompt_id={focused.id} project={focused.project ?? ui.selectedProjectId ?? "default"} />
		{:else}
			<div class="text-muted-foreground p-3 text-xs">Loading…</div>
		{/if}
	{:else if focused.kind === "agent"}
		{#if AgentInspector}
			<AgentInspector agent_id={focused.id} project={focused.project ?? ui.selectedProjectId ?? "default"} />
		{:else}
			<div class="text-muted-foreground p-3 text-xs">Loading…</div>
		{/if}
	{/if}
</aside>
