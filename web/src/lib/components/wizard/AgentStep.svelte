<script lang="ts">
	import { Button } from "$lib/components/ui/button";
	import { Input } from "$lib/components/ui/input";
	import type { Agent } from "$lib/api";
	import { agentStore } from "$lib/assets/AgentStore";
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

	// Provider → conventional default model. Driving model defaults from
	// the provider eliminates the C3 "fake-provider agent saved with
	// gpt-4o-mini" footgun: switch the provider, the model snaps to that
	// provider's idiom (or empty for the local fake driver). User can
	// override and the override persists across the session via wizardDraft.
	const PROVIDER_MODEL_DEFAULTS: Record<string, string> = {
		openai: "gpt-4o-mini",
		claude_code: "claude-sonnet-4-5",
		fake: "",
	};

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
	let name = $state<string>(ui.wizardDraft.agent_name ?? "");
	let provider = $state<string>(ui.wizardDraft.agent_provider ?? "openai");
	let model = $state<string>(
		ui.wizardDraft.agent_model
			?? PROVIDER_MODEL_DEFAULTS[ui.wizardDraft.agent_provider ?? "openai"]
			?? "",
	);
	let toolSet = $state<string>(ui.wizardDraft.agent_tool_set ?? "cube");
	let kind = $state<string>(ui.wizardDraft.agent_kind ?? "solver");
	let submitting = $state(false);
	let error = $state<string | null>(null);

	// Per-field touched tracking for blur-based field errors.
	let touchedName = $state(false);
	let touchedModel = $state(false);

	// Provider switch → snap model to that provider's idiom. We compare
	// against the previous provider's default to avoid stomping a value
	// the user explicitly typed; only auto-rewrite when the field still
	// holds a stale default.
	let prevProvider = provider;
	$effect(() => {
		const cur = provider;
		const prev = prevProvider;
		if (cur === prev) return;
		untrack(() => {
			const stale = model === (PROVIDER_MODEL_DEFAULTS[prev] ?? "");
			if (stale) model = PROVIDER_MODEL_DEFAULTS[cur] ?? "";
			prevProvider = cur;
			// Re-validate model touch state — touching it under one
			// provider doesn't carry to the next.
			touchedModel = false;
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
					<option value="openai">openai</option>
					<option value="claude_code">claude_code</option>
					<option value="fake">fake</option>
				</select>
			</label>
			<label class="grid gap-1">
				<span class="text-muted-foreground">
					Model {#if modelRequired}<span class="req">*</span>{:else}<span class="optional">(optional)</span>{/if}
				</span>
				<Input
					bind:value={model}
					data-testid="wizard-agent-model"
					placeholder={PROVIDER_MODEL_DEFAULTS[provider] || "(none — fake provider)"}
					onblur={() => (touchedModel = true)}
				/>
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
