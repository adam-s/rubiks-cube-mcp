<script lang="ts">
	import { Button } from "$lib/components/ui/button";
	import { Input } from "$lib/components/ui/input";
	import type { Agent, ModelInfo } from "$lib/api";
	import { agentStore } from "$lib/assets/AgentStore";
	import { modelRegistry, PROVIDERS, type Provider } from "$lib/assets/ModelRegistry";
	import { ui } from "$lib/stores/ui.svelte";
	import { untrack } from "svelte";

	interface Props {
		agents: Agent[];
		// The prompt the wizard committed at step 1. New agents are bound to
		// this prompt automatically.
		prompt_id: string;
		onCommit: (args: { agent_id: string; advance: boolean }) => void;
		onBack: () => void;
	}
	let { agents, prompt_id, onCommit, onBack }: Props = $props();

	// Models come from /api/models (the YAML registry); the dropdown is
	// filtered by the selected provider's family. The old hardcoded
	// PROVIDER_MODEL_DEFAULTS map went away with this — registry is the
	// single source of truth.
	let models = $state<ModelInfo[]>([]);
	$effect(() => {
		modelRegistry.list().then((ms) => (models = ms)).catch((e) => {
			console.error("AgentStep: failed to load models", e);
		});
	});

	// Default mode: prefer "pick" when there are existing agents (the
	// common path). Fall to "new" only when the workspace has nothing.
	let mode = $state<"pick" | "new">("new");
	let modeInitialized = false;
	$effect(() => {
		if (modeInitialized) return;
		modeInitialized = true;
		mode = agents.length > 0 ? "pick" : "new";
	});
	let pickedId = $state<string>(
		ui.activeAgentId && agents.some((a) => a.id === ui.activeAgentId)
			? ui.activeAgentId
			: agents[0]?.id ?? "",
	);
	let name = $state<string>(ui.wizardDraft.agent_name ?? "openai-gpt4o-mini");
	let provider = $state<Provider>(
		(ui.wizardDraft.agent_provider as Provider | undefined) ?? "openai",
	);
	let model = $state<string>(ui.wizardDraft.agent_model ?? "");
	let toolSet = $state<string>(ui.wizardDraft.agent_tool_set ?? "cube");
	let kind = $state<string>(ui.wizardDraft.agent_kind ?? "solver");
	let submitting = $state(false);
	let error = $state<string | null>(null);

	// Per-field touched tracking for blur-based field errors.
	let touchedName = $state(false);
	let touchedModel = $state(false);

	// Models for the currently selected provider, derived from the YAML
	// registry. `family` is the catalog axis; the runtime driver is the
	// `provider` field — the registry maps family→provider for us.
	const providerModels = $derived(
		models.filter(
			(m) => (m.family === "openai" && provider === "openai")
				|| (m.family === "anthropic" && provider === "claude_code"),
			// fake driver runs without a model; nothing to list.
		),
	);

	// Provider switch → snap model to the first option in the new
	// family unless the current value is still valid there. The
	// "stale-vs-explicit" heuristic the old PROVIDER_MODEL_DEFAULTS code
	// tried to implement is no longer load-bearing now that the field is
	// a closed dropdown — the user *can't* type a stale value into it.
	let prevProvider = provider;
	$effect(() => {
		const cur = provider;
		const prev = prevProvider;
		if (cur === prev) return;
		untrack(() => {
			if (cur === "fake") {
				model = "";
			} else if (providerModels.length > 0) {
				const ok = providerModels.some(
					(m) => m.id === model || m.aliases.includes(model),
				);
				if (!ok) model = providerModels[0].id;
			}
			prevProvider = cur;
			touchedModel = false;
		});
	});

	// First-load default: once models arrive, if `model` is still empty
	// (no draft, no edit), seed it with the first option in the current
	// provider family. Avoids the "Continue is greyed out and I don't
	// know why" beat where the registry hadn't loaded yet.
	$effect(() => {
		if (model) return;
		if (provider === "fake") return;
		if (providerModels.length === 0) return;
		untrack(() => {
			model = providerModels[0].id;
		});
	});

	$effect(() => {
		// Track local fields only; read+write `ui.wizardDraft` self-loops.
		void name; void provider; void model; void toolSet; void kind;
		untrack(() => {
			ui.wizardDraft = {
				...ui.wizardDraft,
				agent_name: name,
				agent_provider: provider,
				agent_model: model,
				agent_tool_set: toolSet,
				agent_kind: kind,
			};
		});
	});

	const modelRequired = $derived(provider === "openai" || provider === "claude_code");
	const nameMissing = $derived(mode === "new" && !name.trim());
	const modelMissing = $derived(mode === "new" && modelRequired && !model.trim());
	const pickMissing = $derived(mode === "pick" && !pickedId);
	const canCommit = $derived(!submitting && !nameMissing && !modelMissing && !pickMissing);

	async function commit(advance: boolean) {
		if (mode === "new") { touchedName = true; touchedModel = true; }
		if (!canCommit) return;
		submitting = true;
		error = null;
		try {
			let agent_id: string;
			if (mode === "pick") {
				agent_id = pickedId;
			} else {
				const ws = ui.selectedWorkspaceId ?? "default";
				const saved = await agentStore.put({
					workspace: ws,
					agent: {
						name,
						provider,
						model: model || null,
						tool_set: toolSet || null,
						prompt_id,
						kind,
						default_config: {},
					},
				});
				agent_id = saved.id;
				ui.bumpReload();
			}
			ui.activeAgentId = agent_id;
			onCommit({ agent_id, advance });
		} catch (e) {
			error = (e as Error).message;
		} finally {
			submitting = false;
		}
	}
</script>

<div class="step-body" data-testid="wizard-step-agent">
	<div class="mode-tabs" role="tablist" aria-label="Agent source">
		<button
			type="button"
			role="tab"
			class="mode-tab"
			class:on={mode === "pick"}
			aria-selected={mode === "pick"}
			onclick={() => (mode = "pick")}
			disabled={agents.length === 0}
			data-testid="wizard-agent-mode-pick"
		>pick existing{#if agents.length === 0} (none yet){/if}</button>
		<button
			type="button"
			role="tab"
			class="mode-tab"
			class:on={mode === "new"}
			aria-selected={mode === "new"}
			onclick={() => (mode = "new")}
			data-testid="wizard-agent-mode-new"
		>new</button>
	</div>

	{#if mode === "new"}
		<label class="grid gap-1">
			<span class="text-muted-foreground">Name <span class="req">*</span></span>
			<Input
				bind:value={name}
				data-testid="wizard-agent-name"
				placeholder="openai-gpt4o-mini"
				onblur={() => (touchedName = true)}
			/>
			{#if touchedName && nameMissing}<span class="field-err">Give the agent a name.</span>{/if}
		</label>
		<div class="grid grid-cols-2 gap-2">
			<label class="grid gap-1">
				<span class="text-muted-foreground">Provider <span class="req">*</span></span>
				<select bind:value={provider} class="border-input bg-background h-8 rounded-md border px-2 text-xs" data-testid="wizard-agent-provider">
					{#each PROVIDERS as p (p)}
						<option value={p}>{p}</option>
					{/each}
				</select>
			</label>
			<label class="grid gap-1">
				<span class="text-muted-foreground">
					Model {#if modelRequired}<span class="req">*</span>{:else}<span class="optional">(optional)</span>{/if}
				</span>
				{#if provider === "fake"}
					<Input value="(none — fake driver)" disabled data-testid="wizard-agent-model" />
				{:else if providerModels.length === 0}
					<Input value="(loading…)" disabled data-testid="wizard-agent-model" />
				{:else}
					<select
						bind:value={model}
						class="border-input bg-background h-8 rounded-md border px-2 text-xs"
						data-testid="wizard-agent-model"
						onblur={() => (touchedModel = true)}
					>
						{#each providerModels as m (m.id)}
							<option value={m.id}>{m.display_name} ({m.id})</option>
						{/each}
					</select>
				{/if}
				{#if touchedModel && modelMissing}<span class="field-err">{provider} requires a model.</span>{/if}
			</label>
			<label class="grid gap-1">
				<span class="text-muted-foreground">Tool set</span>
				<Input bind:value={toolSet} />
			</label>
			<label class="grid gap-1">
				<span class="text-muted-foreground">Kind</span>
				<select bind:value={kind} class="border-input bg-background h-8 rounded-md border px-2 text-xs">
					<option value="solver">solver</option>
					<option value="orchestrator">orchestrator</option>
					<option value="critic">critic</option>
				</select>
			</label>
		</div>
		<p class="hint">This agent will be bound to the prompt from step 1.</p>
	{:else}
		<label class="grid gap-1">
			<span class="text-muted-foreground">Agent</span>
			<select bind:value={pickedId} class="border-input bg-background h-8 rounded-md border px-2 text-xs" data-testid="wizard-agent-pick">
				{#each agents as a (a.id)}
					<option value={a.id}>{a.name} · {a.model ?? a.provider}</option>
				{/each}
			</select>
		</label>
	{/if}

	{#if error}<p class="err" data-testid="wizard-agent-error">{error}</p>{/if}

	<p class="next-hint">Next · set max turns + budget, then launch.</p>

	<div class="ctas">
		<Button variant="ghost" onclick={onBack}>← Back</Button>
		<div class="ctas-right">
			<button
				type="button"
				class="off-ramp"
				onclick={() => commit(false)}
				disabled={!canCommit}
				data-testid="wizard-agent-save-exit"
			>
				{mode === "new" ? "save without continuing" : "use this agent without continuing"}
			</button>
			<Button onclick={() => commit(true)} disabled={!canCommit} data-testid="wizard-agent-continue">
				Continue →
			</Button>
		</div>
	</div>
</div>

<style>
	.step-body { display: grid; gap: 10px; }
	.mode-tabs { display: flex; gap: 0; border-bottom: 1px solid var(--border-soft); margin-bottom: 4px; }
	.mode-tab {
		background: transparent; border: 0;
		color: var(--text-muted);
		font-size: 11px;
		font-family: "JetBrains Mono", ui-monospace, monospace;
		padding: 4px 10px; cursor: pointer;
		border-bottom: 1px solid transparent; margin-bottom: -1px;
	}
	.mode-tab:disabled { cursor: not-allowed; opacity: 0.6; }
	.mode-tab.on { color: var(--text-primary); border-bottom-color: var(--accent); }
	.req { color: var(--status-error); margin-left: 1px; }
	.optional { color: var(--text-muted); font-size: 10px; margin-left: 4px; }
	.field-err { color: var(--status-error); font-size: 10.5px; }
	.hint { color: var(--text-muted); font-size: 10.5px; }
	.err { color: var(--status-error); font-size: 11px; }
	.next-hint { color: var(--text-muted); font-size: 10.5px; padding-top: 2px; border-top: 1px solid var(--border-soft); margin: 4px 0 0; }
	.ctas { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-top: 4px; }
	.ctas-right { display: flex; align-items: center; gap: 12px; }
	.off-ramp {
		background: transparent; border: 0;
		color: var(--text-muted);
		font-size: 11px;
		font-family: "JetBrains Mono", ui-monospace, monospace;
		text-decoration: underline;
		text-decoration-color: var(--border-soft);
		text-underline-offset: 3px;
		cursor: pointer;
		padding: 4px 0;
	}
	.off-ramp:hover:not(:disabled) { color: var(--text-secondary); }
	.off-ramp:disabled { opacity: 0.4; cursor: not-allowed; }
</style>
