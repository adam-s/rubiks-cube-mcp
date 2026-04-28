<script lang="ts">
	import * as Dialog from "$lib/components/ui/dialog";
	import { Button } from "$lib/components/ui/button";
	import { Input } from "$lib/components/ui/input";
	import type { Agent, ModelInfo, PromptListItem } from "$lib/api";
	import { agentStore } from "$lib/assets/AgentStore";
	import { promptStore } from "$lib/assets/PromptStore";
	import { modelRegistry, PROVIDERS, type Provider } from "$lib/assets/ModelRegistry";
	import { ui } from "$lib/stores/ui.svelte";

	interface Props {
		open: boolean;
		setOpen: (v: boolean) => void;
		mode: "create" | "edit";
		initial?: Partial<Agent>;
		onSaved?: (a: Agent) => void;
	}
	let { open = $bindable(), setOpen, mode, initial, onSaved }: Props = $props();

	let name = $state(initial?.name ?? "");
	let provider = $state<Provider>((initial?.provider as Provider | undefined) ?? "openai");
	let model = $state(initial?.model ?? "");
	let toolSet = $state(initial?.tool_set ?? "cube");
	let promptId = $state(initial?.prompt_id ?? "");
	let kind = $state(initial?.kind ?? "solver");
	let configJson = $state(JSON.stringify(initial?.default_config ?? {}, null, 2));
	let prompts = $state<PromptListItem[]>([]);
	let models = $state<ModelInfo[]>([]);
	let submitting = $state(false);
	let error = $state<string | null>(null);

	$effect(() => {
		if (!open) return;
		const ws = ui.selectedWorkspaceId;
		if (!ws) return;
		promptStore.list({ workspace: ws }).then((p) => (prompts = p)).catch((e) => {
			console.error("AgentFormDialog: failed to load prompts", e);
			error = `Failed to load prompts: ${(e as Error).message}`;
		});
		modelRegistry.list().then((ms) => (models = ms)).catch((e) => {
			console.error("AgentFormDialog: failed to load models", e);
			error = `Failed to load models: ${(e as Error).message}`;
		});
	});

	$effect(() => {
		if (initial) {
			name = initial.name ?? "";
			provider = (initial.provider as Provider | undefined) ?? "openai";
			model = initial.model ?? "";
			toolSet = initial.tool_set ?? "cube";
			promptId = initial.prompt_id ?? "";
			kind = initial.kind ?? "solver";
			configJson = JSON.stringify(initial.default_config ?? {}, null, 2);
		}
	});

	const providerModels = $derived(
		models.filter(
			(m) => (m.family === "openai" && provider === "openai")
				|| (m.family === "anthropic" && provider === "claude_code"),
		),
	);

	// Provider switch → snap model to a valid option (registry-aware,
	// not a hardcoded map). On `fake` we clear it: fake driver runs
	// modelless and rejects any value.
	$effect(() => {
		if (provider === "fake") { model = ""; return; }
		if (providerModels.length === 0) return;
		if (providerModels.some((m) => m.id === model || m.aliases.includes(model))) return;
		model = providerModels[0].id;
	});

	async function onSubmit() {
		submitting = true;
		error = null;
		try {
			const ws = ui.selectedWorkspaceId ?? "default";
			let cfg: Record<string, unknown> = {};
			try { cfg = JSON.parse(configJson || "{}"); } catch {
				throw new Error("default_config: invalid JSON");
			}
			const body: Partial<Agent> & { name: string; provider: string } = {
				name,
				provider,
				model: model || null,
				tool_set: toolSet || null,
				prompt_id: promptId || null,
				kind,
				default_config: cfg,
			};
			let saved: Agent;
			if (mode === "create") {
				saved = await agentStore.put({ workspace: ws, agent: body });
			} else if (initial?.id) {
				saved = await agentStore.update(initial.id, body, { workspace: ws });
			} else {
				throw new Error("missing agent id");
			}
			onSaved?.(saved);
			setOpen(false);
		} catch (e) {
			error = (e as Error).message;
		} finally {
			submitting = false;
		}
	}
</script>

<Dialog.Root bind:open>
	<Dialog.Content data-testid="agent-form-dialog">
		<Dialog.Header>
			<Dialog.Title>{mode === "create" ? "New agent" : "Edit agent"}</Dialog.Title>
		</Dialog.Header>
		<div class="grid gap-2 text-xs">
			<label class="grid gap-1">
				<span class="text-muted-foreground">Name</span>
				<Input bind:value={name} data-testid="agent-name" />
			</label>
			<div class="grid grid-cols-2 gap-2">
				<label class="grid gap-1">
					<span class="text-muted-foreground">Provider</span>
					<select bind:value={provider} class="border-border bg-background rounded-md border px-2 py-1">
						{#each PROVIDERS as p (p)}
							<option value={p}>{p}</option>
						{/each}
					</select>
				</label>
				<label class="grid gap-1">
					<span class="text-muted-foreground">Model</span>
					{#if provider === "fake"}
						<Input value="(none — fake driver)" disabled data-testid="agent-model" />
					{:else if providerModels.length === 0}
						<Input value="(loading…)" disabled data-testid="agent-model" />
					{:else}
						<select
							bind:value={model}
							class="border-border bg-background rounded-md border px-2 py-1"
							data-testid="agent-model"
						>
							{#each providerModels as m (m.id)}
								<option value={m.id}>{m.display_name} ({m.id})</option>
							{/each}
						</select>
					{/if}
				</label>
				<label class="grid gap-1">
					<span class="text-muted-foreground">Tool set</span>
					<Input bind:value={toolSet} />
				</label>
				<label class="grid gap-1">
					<span class="text-muted-foreground">Kind</span>
					<select bind:value={kind} class="border-border bg-background rounded-md border px-2 py-1">
						<option value="solver">solver</option>
						<option value="orchestrator">orchestrator</option>
						<option value="critic">critic</option>
					</select>
				</label>
			</div>
			<label class="grid gap-1">
				<span class="text-muted-foreground">Prompt</span>
				<select bind:value={promptId} class="border-border bg-background rounded-md border px-2 py-1" data-testid="agent-prompt">
					<option value="">(none)</option>
					{#each prompts as p (p.id)}
						<option value={p.id}>{p.name} v{p.version}</option>
					{/each}
				</select>
			</label>
			<label class="grid gap-1">
				<span class="text-muted-foreground">Default config (JSON)</span>
				<textarea
					bind:value={configJson}
					rows="4"
					class="border-border bg-background rounded-md border px-2 py-1 font-mono"
				></textarea>
			</label>
			{#if error}<p class="text-destructive">{error}</p>{/if}
		</div>
		<Dialog.Footer>
			<Button variant="outline" onclick={() => setOpen(false)}>Cancel</Button>
			<Button onclick={onSubmit} disabled={submitting} data-testid="agent-submit">
				{mode === "create" ? "Create" : "Save"}
			</Button>
		</Dialog.Footer>
	</Dialog.Content>
</Dialog.Root>
