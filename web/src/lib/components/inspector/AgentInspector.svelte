<script lang="ts">
	import type { Agent, PromptListItem, RecentRun } from "$lib/api";
	import { agentStore } from "$lib/assets/AgentStore";
	import { promptStore } from "$lib/assets/PromptStore";
	import { runStore } from "$lib/assets/RunStore";
	import { Badge } from "$lib/components/ui/badge";
	import { Button } from "$lib/components/ui/button";
	import { ui } from "$lib/stores/ui.svelte";
	import { timeago } from "$lib/format";
	// eslint-disable-next-line @typescript-eslint/no-explicit-any
	let AgentFormDialog = $state<any>(null);

	interface Props {
		agent_id: string;
		workspace: string;
	}
	let { agent_id, workspace }: Props = $props();

	let agent = $state<Agent | null>(null);
	let prompts = $state<PromptListItem[]>([]);
	let recentRuns = $state<RecentRun[]>([]);
	let error = $state<string | null>(null);
	let editOpen = $state(false);
	let reload = $state(0);

	$effect(() => {
		if (editOpen && !AgentFormDialog) {
			import("$lib/components/library/AgentFormDialog.svelte").then((m) => (AgentFormDialog = m.default));
		}
	});

	$effect(() => {
		const id = agent_id;
		const ws = workspace;
		void reload;
		let cancelled = false;
		agentStore.get(id, { workspace: ws }).then((a) => { if (!cancelled) agent = a; }).catch((e) => { if (!cancelled) error = (e as Error).message; });
		promptStore.list({ workspace: ws }).then((pp) => { if (!cancelled) prompts = pp; }).catch((e) => {
			console.error("AgentInspector: failed to load prompts", e);
			if (!cancelled) error = `Failed to load prompts: ${(e as Error).message}`;
		});
		runStore.recent(ws, 50).then((rr) => { if (!cancelled) recentRuns = rr; }).catch((e) => {
			console.error("AgentInspector: failed to load recent runs", e);
			if (!cancelled) error = `Failed to load recent runs: ${(e as Error).message}`;
		});
		return () => { cancelled = true; };
	});

	const linkedPrompt = $derived(prompts.find((pp) => pp.id === agent?.prompt_id) ?? null);
	const filteredRuns = $derived.by(() => {
		const a = agent;
		if (!a) return [];
		return recentRuns
			.filter((r) => {
				const meta = (r as unknown as { meta?: { agent_id?: string } }).meta;
				return meta?.agent_id === a.id;
			})
			.slice(0, 5);
	});

	function newRun() {
		if (!agent) return;
		ui.launchPrefill = { agent_id: agent.id, mode: "single" };
		ui.launchDialogOpen = true;
	}

	async function duplicate() {
		if (!agent) return;
		const ws = ui.selectedWorkspaceId ?? workspace;
		try {
			const dup = await agentStore.put({
				workspace: ws,
				agent: {
					name: agent.name + " (copy)",
					provider: agent.provider,
					model: agent.model,
					tool_set: agent.tool_set,
					prompt_id: agent.prompt_id,
					kind: agent.kind,
					default_config: agent.default_config,
				},
			});
			ui.focused = { kind: "agent", id: dup.id };
		} catch (e) {
			error = (e as Error).message;
		}
	}

	let deleteArmed = $state(false);
	let deleteTimer: ReturnType<typeof setTimeout> | null = null;
	let deleteError = $state<string | null>(null);

	function disarmDelete() {
		deleteArmed = false;
		if (deleteTimer) { clearTimeout(deleteTimer); deleteTimer = null; }
	}

	async function onDelete() {
		if (!agent) return;
		if (!deleteArmed) {
			deleteArmed = true;
			deleteError = null;
			deleteTimer = setTimeout(disarmDelete, 4000);
			return;
		}
		disarmDelete();
		const id = agent.id;
		try {
			await agentStore.delete(id, { workspace });
			// Mirror PromptInspector.onDelete: clear active id alongside
			// focused so any consumer keyed on `ui.activeAgentId` doesn't
			// re-fetch a deleted entity.
			if (ui.activeAgentId === id) ui.activeAgentId = null;
			ui.focused = null;
			ui.bumpReload();
		} catch (e) {
			deleteError = (e as Error).message;
		}
	}
</script>

<div class="grid gap-3 p-3 text-xs" data-testid="agent-inspector">
	{#if error}
		<p class="text-destructive">{error}</p>
	{:else if !agent}
		<p class="text-muted-foreground">Loading agent…</p>
	{:else}
		<div class="grid gap-1 min-w-0">
			<div class="text-muted-foreground uppercase tracking-wide">Agent</div>
			<div class="flex items-center gap-1.5 min-w-0">
				<span class="font-medium truncate min-w-0">{agent.name}</span>
				<Badge variant="secondary" class="shrink-0">{agent.kind}</Badge>
			</div>
			<div class="font-mono text-muted-foreground break-all">{agent.provider}{agent.model ? "/" + agent.model : ""}</div>
		</div>

		<div class="grid gap-1 min-w-0">
			<div class="text-muted-foreground uppercase tracking-wide">Tool set</div>
			<div class="font-mono break-all">{agent.tool_set ?? "—"}</div>
		</div>

		<div class="grid gap-1">
			<div class="text-muted-foreground uppercase tracking-wide">Prompt</div>
			{#if linkedPrompt}
				<button
					type="button"
					class="text-primary text-left underline"
					onclick={() => (ui.focused = { kind: "prompt", id: linkedPrompt.id })}
					data-testid="agent-linked-prompt"
				>{linkedPrompt.name} v{linkedPrompt.version}</button>
			{:else}
				<span class="text-muted-foreground">—</span>
			{/if}
		</div>

		<div class="grid gap-1">
			<div class="text-muted-foreground uppercase tracking-wide">Default config</div>
			{#if Object.keys(agent.default_config ?? {}).length === 0}
				<span class="text-muted-foreground">—</span>
			{:else}
				<table class="w-full text-[11px]">
					<tbody>
						{#each Object.entries(agent.default_config) as [k, v] (k)}
							<tr>
								<td class="text-muted-foreground pr-2">{k}</td>
								<td class="font-mono">{typeof v === "object" ? JSON.stringify(v) : String(v)}</td>
							</tr>
						{/each}
					</tbody>
				</table>
			{/if}
		</div>

		<div class="grid gap-1">
			<div class="text-muted-foreground uppercase tracking-wide">Recent runs (5)</div>
			{#if filteredRuns.length === 0}
				<span class="text-muted-foreground">none</span>
			{:else}
				<ul class="grid gap-0.5">
					{#each filteredRuns as r (r.run_id)}
						<li class="font-mono text-[10px] flex justify-between">
							<span class="truncate">{r.run_id}</span>
							<span class="text-muted-foreground">{r.started_ns ? timeago(r.started_ns) : ""}</span>
						</li>
					{/each}
				</ul>
			{/if}
		</div>

		<div class="flex flex-col gap-1.5">
			<Button variant="default" size="sm" onclick={newRun} data-testid="agent-new-run">New run</Button>
			<Button variant="outline" size="sm" onclick={() => (editOpen = true)} data-testid="agent-edit">Edit</Button>
			<Button variant="outline" size="sm" onclick={duplicate} data-testid="agent-duplicate">Duplicate</Button>
			<Button
				variant="outline"
				size="sm"
				onclick={onDelete}
				onblur={disarmDelete}
				class="text-destructive hover:text-destructive"
				data-testid="agent-delete-btn"
				data-armed={deleteArmed}
			>{deleteArmed ? "Click again to confirm" : "Delete agent"}</Button>
			{#if deleteError}<p class="text-destructive" data-testid="agent-delete-error">{deleteError}</p>{/if}
		</div>
	{/if}
</div>

{#if agent && AgentFormDialog}
	<AgentFormDialog
		bind:open={editOpen}
		setOpen={(v: boolean) => (editOpen = v)}
		mode="edit"
		initial={agent}
		onSaved={(a: Agent) => { agent = a; reload += 1; }}
	/>
{/if}
