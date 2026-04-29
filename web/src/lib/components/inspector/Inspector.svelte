<script lang="ts">
	import type { RunEvent } from "$lib/api";
	import { ui } from "$lib/stores/ui.svelte";
	import { eventKey } from "$lib/events";
	import { HeaderBar } from "$lib/components/ui/header-bar";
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
	class="dash-inspector"
	data-testid="inspector"
>
	<span class="spine" aria-hidden="true"></span>
	<HeaderBar label="inspector" testid="inspector-header" />
	{#if !focused}
		<div class="empty" data-testid="inspector-empty">
			Pick a run from the sidebar — selection drives this pane.
		</div>
	{:else if focused.kind === "run"}
		<RunInspector
			run_id={focused.id}
			workspace={focused.workspace ?? ui.selectedWorkspaceId ?? ""}
			session_id={focused.session_id ?? ui.selectedSessionId ?? ""}
		/>
	{:else if focused.kind === "event"}
		<EventInspector event={focusedEvent} {events} />
	{:else if focused.kind === "prompt"}
		{#if PromptInspector}
			<PromptInspector prompt_id={focused.id} workspace={focused.workspace ?? ui.selectedWorkspaceId ?? "default"} />
		{:else}
			<div class="empty">Loading…</div>
		{/if}
	{:else if focused.kind === "agent"}
		{#if AgentInspector}
			<AgentInspector agent_id={focused.id} workspace={focused.workspace ?? ui.selectedWorkspaceId ?? "default"} />
		{:else}
			<div class="empty">Loading…</div>
		{/if}
	{/if}
</aside>
