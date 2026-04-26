<script lang="ts">
	import type { Agent, PromptListItem } from "$lib/api";
	import { promptStore } from "$lib/assets/PromptStore";
	import { agentStore } from "$lib/assets/AgentStore";
	import { ui } from "$lib/stores/ui.svelte";
	import { Badge } from "$lib/components/ui/badge";
	import { Button } from "$lib/components/ui/button";
	import { cn } from "$lib/utils";
	// eslint-disable-next-line @typescript-eslint/no-explicit-any
	let NewPromptDialog = $state<any>(null);
	// eslint-disable-next-line @typescript-eslint/no-explicit-any
	let AgentFormDialog = $state<any>(null);

	let prompts = $state<PromptListItem[]>([]);
	let agents = $state<Agent[]>([]);
	let loadVersion = $state(0);
	let loadError = $state<string | null>(null);

	$effect(() => {
		const ws = ui.selectedWorkspaceId;
		void loadVersion;
		if (!ws) return;
		loadError = null;
		promptStore.list({ workspace: ws }).then((p) => (prompts = p)).catch((e) => {
			console.error("LibraryList: failed to load prompts", e);
			loadError = `Failed to load prompts: ${(e as Error).message}`;
		});
		agentStore.list({ workspace: ws }).then((a) => (agents = a)).catch((e) => {
			console.error("LibraryList: failed to load agents", e);
			loadError = `Failed to load agents: ${(e as Error).message}`;
		});
	});

	function refresh() { loadVersion += 1; }

	let newPromptOpen = $state(false);
	let newAgentOpen = $state(false);

	$effect(() => {
		if (newPromptOpen && !NewPromptDialog) {
			import("./NewPromptDialog.svelte").then((m) => (NewPromptDialog = m.default));
		}
		if (newAgentOpen && !AgentFormDialog) {
			import("./AgentFormDialog.svelte").then((m) => (AgentFormDialog = m.default));
		}
	});

	function focusPrompt(id: string) { ui.focused = { kind: "prompt", id }; }
	function focusAgent(id: string) { ui.focused = { kind: "agent", id }; }
</script>

<div class="flex border-b text-xs">
	<button
		type="button"
		class={cn("flex-1 px-3 py-1.5", ui.librarySection === "prompts" ? "border-b-2 border-primary font-medium" : "text-muted-foreground")}
		onclick={() => (ui.librarySection = "prompts")}
		data-testid="library-tab-prompts"
	>Prompts</button>
	<button
		type="button"
		class={cn("flex-1 px-3 py-1.5", ui.librarySection === "agents" ? "border-b-2 border-primary font-medium" : "text-muted-foreground")}
		onclick={() => (ui.librarySection = "agents")}
		data-testid="library-tab-agents"
	>Agents</button>
</div>

{#if loadError}
	<p class="text-muted-foreground px-2 py-1 text-[11px]" data-testid="library-load-error">{loadError}</p>
{/if}

<div class="flex-1 overflow-y-auto px-1 pb-2 text-xs">
	{#if ui.librarySection === "agents"}
		{#if agents.length === 0}
			<p class="text-muted-foreground px-2 py-2">No agents yet.</p>
		{:else}
			<ul class="flex flex-col gap-0.5" data-testid="agent-list">
				{#each agents as a (a.id)}
					<li>
						<button
							type="button"
							class={cn(
								"w-full rounded-md px-2 py-1.5 text-left hover:bg-muted",
								ui.focused?.kind === "agent" && ui.focused.id === a.id && "bg-muted"
							)}
							onclick={() => focusAgent(a.id)}
							data-testid="agent-row"
						>
							<div class="flex items-center gap-1.5">
								<span class="font-medium truncate">{a.name}</span>
								<Badge variant="secondary">{a.kind}</Badge>
							</div>
							<div class="text-muted-foreground font-mono text-[10px]">
								{a.provider}{a.model ? "/" + a.model : ""}
							</div>
						</button>
					</li>
				{/each}
			</ul>
		{/if}
		<div class="px-2 pt-2">
			<Button variant="outline" size="xs" onclick={() => (newAgentOpen = true)} data-testid="new-agent-btn">+ New agent</Button>
		</div>
	{:else}
		{#if prompts.length === 0}
			<p class="text-muted-foreground px-2 py-2">No prompts yet.</p>
		{:else}
			<ul class="flex flex-col gap-0.5" data-testid="prompt-list">
				{#each prompts as p (p.id)}
					<li>
						<button
							type="button"
							class={cn(
								"w-full rounded-md px-2 py-1.5 text-left hover:bg-muted",
								ui.focused?.kind === "prompt" && ui.focused.id === p.id && "bg-muted"
							)}
							onclick={() => focusPrompt(p.id)}
							data-testid="prompt-row"
						>
							<div class="flex items-center gap-1.5">
								<span class="font-medium truncate">{p.name}</span>
								<Badge variant="outline">v{p.version}</Badge>
							</div>
							<div class="text-muted-foreground font-mono text-[10px] truncate">{p.id}</div>
						</button>
					</li>
				{/each}
			</ul>
		{/if}
		<div class="px-2 pt-2">
			<Button variant="outline" size="xs" onclick={() => (newPromptOpen = true)} data-testid="new-prompt-btn">+ New prompt</Button>
		</div>
	{/if}
</div>

{#if NewPromptDialog}
	<NewPromptDialog
		bind:open={newPromptOpen}
		setOpen={(v: boolean) => (newPromptOpen = v)}
		onCreated={refresh}
	/>
{/if}
{#if AgentFormDialog}
	<AgentFormDialog
		bind:open={newAgentOpen}
		setOpen={(v: boolean) => (newAgentOpen = v)}
		mode="create"
		onSaved={refresh}
	/>
{/if}
