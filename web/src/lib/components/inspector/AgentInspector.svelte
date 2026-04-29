<script lang="ts">
	import type { Agent, PromptListItem, RecentRun } from "$lib/api";
	import { agentStore } from "$lib/assets/AgentStore";
	import { promptStore } from "$lib/assets/PromptStore";
	import { runStore } from "$lib/assets/RunStore";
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
	const configEntries = $derived(Object.entries(agent?.default_config ?? {}));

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
			if (ui.activeAgentId === id) ui.activeAgentId = null;
			ui.focused = null;
			ui.bumpReload();
		} catch (e) {
			deleteError = (e as Error).message;
		}
	}
</script>

<div class="dash-ins" data-testid="agent-inspector">
	{#if error}
		<p class="err">{error}</p>
	{:else if !agent}
		<p class="muted">Loading agent…</p>
	{:else}
		<div class="head">
			<span class="lbl">AGENT</span>
			<span class="evname">{agent.name}</span>
			<span class="sev">{agent.kind}</span>
		</div>
		<div class="id">{agent.provider}{agent.model ? "/" + agent.model : ""}</div>

		<dl class="grid">
			<dt>tool set</dt><dd>{agent.tool_set ?? "—"}</dd>
			<dt>prompt</dt>
			<dd>
				{#if linkedPrompt}
					<button
						type="button"
						class="link"
						onclick={() => (ui.focused = { kind: "prompt", id: linkedPrompt.id })}
						data-testid="agent-linked-prompt"
					>{linkedPrompt.name} v{linkedPrompt.version}</button>
				{:else}
					—
				{/if}
			</dd>
		</dl>

		{#if configEntries.length > 0}
			<div>
				<div class="block-lbl">default config</div>
				<dl class="grid kv">
					{#each configEntries as [k, v] (k)}
						<dt>{k}</dt>
						<dd>{typeof v === "object" ? JSON.stringify(v) : String(v)}</dd>
					{/each}
				</dl>
			</div>
		{/if}

		<div>
			<div class="block-lbl">recent runs (5)</div>
			{#if filteredRuns.length === 0}
				<span class="muted">none</span>
			{:else}
				<ul class="recent">
					{#each filteredRuns as r (r.run_id)}
						<li>
							<span class="rid">{r.run_id}</span>
							<span class="rtime">{r.started_ns ? timeago(r.started_ns) : ""}</span>
						</li>
					{/each}
				</ul>
			{/if}
		</div>

		<div class="actions" data-testid="agent-actions">
			<div class="action-group primary" aria-label="Agent launch actions">
				<button type="button" class="act" onclick={newRun} data-testid="agent-new-run">New run</button>
				<button type="button" class="act" onclick={() => (editOpen = true)} data-testid="agent-edit">Edit</button>
			</div>
			<div class="action-group utility" aria-label="Agent utility actions">
				<button type="button" class="act" onclick={duplicate} data-testid="agent-duplicate">Duplicate</button>
			</div>
			<div class="action-group destructive" aria-label="Agent destructive actions">
				<button
					type="button"
					class="act danger"
					onclick={onDelete}
					onblur={disarmDelete}
					data-testid="agent-delete-btn"
					data-armed={deleteArmed}
				>{deleteArmed ? "Click again to confirm" : "Delete agent"}</button>
			</div>
			{#if deleteError}<span class="err" data-testid="agent-delete-error">{deleteError}</span>{/if}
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

<style>
	/* dl.grid.kv — the default-config dump uses the same key/value
	   skeleton as the main facts dl, but with a wider key column to fit
	   config names. break-all on values keeps long JSON from forcing
	   horizontal scroll inside the inspector. */
	.kv :global(dt) { font-size: 10px; }
	.kv :global(dd) { word-break: break-all; }

	/* Linked-prompt button — matches the rest of the dl.grid dd
	   typography but reads as actionable. */
	.link {
		background: transparent;
		border: 0;
		padding: 0;
		color: var(--accent);
		font: inherit;
		text-align: left;
		cursor: pointer;
	}
	.link:hover { text-decoration: underline; }
	.link:focus-visible { outline: 1px solid var(--accent); outline-offset: 2px; }

	/* Recent runs — compact mono rows showing run id + started timeago. */
	.recent {
		list-style: none; margin: 0; padding: 0;
		display: grid; gap: 1px;
	}
	.recent li {
		display: flex; justify-content: space-between; gap: 8px;
		font-family: var(--font-mono);
		font-size: 10px; color: var(--text-muted);
	}
	.recent .rid {
		min-width: 0;
		overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
		color: var(--text-secondary);
	}
	.recent .rtime { flex-shrink: 0; }
</style>
