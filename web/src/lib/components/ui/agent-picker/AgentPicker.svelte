<script lang="ts">
	// Searchable agent picker with inline create. Replaces the plain
	// <select> + "create one in Library" off-ramp that forced the user
	// to leave EvolveDialog / wizard hire mode to author a new agent.
	//
	// Two states inside the popover panel:
	//   • "list"   — search input + filtered list of existing agents +
	//                synthetic "+ create agent <query>" row.
	//   • "form"   — three-field mini-form (name, provider+model, system
	//                prompt placeholder via tool_set). Submit creates +
	//                auto-selects in one round-trip; popover closes.
	//
	// Filter rule by kind:
	//   • slot "orchestrator" → only agents with kind === "orchestrator"
	//   • slot "solver"       → everything else (solver/critic/etc.)
	// Same rule the EvolveDialog used to enforce inline.
	import { Popover } from "bits-ui";
	import { Input } from "$lib/components/ui/input";
	import { Button } from "$lib/components/ui/button";
	import { agentStore } from "$lib/assets/AgentStore";
	import { modelRegistry, PROVIDERS, type Provider } from "$lib/assets/ModelRegistry";
	import type { Agent, ModelInfo } from "$lib/api";
	import { humanizeApiError } from "$lib/api";
	import { logErr } from "$lib/debug";

	type Slot = "orchestrator" | "solver";

	interface Props {
		slot: Slot;
		value: string;
		agents: Agent[];
		workspace: string;
		disabled?: boolean;
		placeholder?: string;
		testId?: string;
		onSelect: (agent_id: string) => void;
		onCreated?: (agent: Agent) => void;
	}
	let {
		slot,
		value,
		agents,
		workspace,
		disabled = false,
		placeholder,
		testId,
		onSelect,
		onCreated,
	}: Props = $props();

	let open = $state(false);
	let query = $state("");
	let mode = $state<"list" | "form">("list");
	let activeIndex = $state(0);

	const eligible = $derived(
		agents.filter((a) =>
			slot === "orchestrator" ? a.kind === "orchestrator" : a.kind !== "orchestrator",
		),
	);

	const filtered = $derived.by(() => {
		const q = query.trim().toLowerCase();
		if (!q) return eligible;
		return eligible.filter((a) => {
			const hay = `${a.name} ${a.model ?? ""} ${a.provider}`.toLowerCase();
			return hay.includes(q);
		});
	});

	const exactMatch = $derived(
		filtered.some((a) => a.name.toLowerCase() === query.trim().toLowerCase()),
	);

	// Create row is ALWAYS visible at the bottom of the list — the
	// inline-create flow is the whole point of this picker, not an
	// edge-case discovery surfaced by typing a non-matching name. Only
	// hide when the query exactly matches an existing agent (clicking
	// "+ create 'X'" would be confusing when X already exists).
	const showCreateRow = $derived(!exactMatch);

	// activeIndex bounds: filtered list rows + (showCreateRow ? 1 : 0).
	const rowCount = $derived(filtered.length + (showCreateRow ? 1 : 0));
	$effect(() => {
		if (activeIndex >= rowCount) activeIndex = Math.max(0, rowCount - 1);
	});

	const selected = $derived(agents.find((a) => a.id === value) ?? null);
	const triggerLabel = $derived.by(() => {
		if (selected) return `${selected.name} · ${selected.model ?? selected.provider}`;
		return placeholder ?? `pick ${slot} agent`;
	});

	function pickRow(idx: number) {
		if (idx < filtered.length) {
			onSelect(filtered[idx].id);
			open = false;
			return;
		}
		// the create row
		mode = "form";
	}

	function onInputKey(e: KeyboardEvent) {
		if (e.key === "ArrowDown") {
			e.preventDefault();
			activeIndex = Math.min(rowCount - 1, activeIndex + 1);
		} else if (e.key === "ArrowUp") {
			e.preventDefault();
			activeIndex = Math.max(0, activeIndex - 1);
		} else if (e.key === "Enter") {
			e.preventDefault();
			if (rowCount === 0) return;
			pickRow(activeIndex);
		} else if (e.key === "Escape") {
			open = false;
		}
	}

	$effect(() => {
		if (open) {
			query = "";
			mode = "list";
			activeIndex = 0;
		}
	});

	// ── inline-create mini-form ──────────────────────────────────────
	let models = $state<ModelInfo[]>([]);
	$effect(() => {
		modelRegistry.list().then((ms) => (models = ms)).catch((e) => {
			logErr("AgentPicker.modelRegistry", "load failed", e);
		});
	});

	let formName = $state("");
	let formProvider = $state<Provider>("openai");
	let formModel = $state<string>("");
	let formSubmitting = $state(false);
	let formError = $state<string | null>(null);

	$effect(() => {
		if (mode === "form") {
			// Pre-fill name with the query the user typed when they
			// pressed "+ create". Only seed once per entry into the form.
			formName = query.trim();
			formProvider = "openai";
			formModel = "";
			formError = null;
		}
	});

	const formProviderModels = $derived(
		models.filter(
			(m) => (m.family === "openai" && formProvider === "openai")
				|| (m.family === "anthropic" && formProvider === "claude_code"),
		),
	);

	$effect(() => {
		if (mode !== "form") return;
		if (formProvider === "fake") {
			formModel = "";
			return;
		}
		if (!formModel && formProviderModels.length > 0) {
			formModel = formProviderModels[0].id;
		}
	});

	const formModelRequired = $derived(
		formProvider === "openai" || formProvider === "claude_code",
	);
	const formCanSubmit = $derived(
		!formSubmitting
			&& formName.trim().length > 0
			&& (!formModelRequired || formModel.trim().length > 0),
	);

	async function submitForm() {
		if (!formCanSubmit) return;
		formSubmitting = true;
		formError = null;
		try {
			const created = await agentStore.put({
				workspace,
				agent: {
					name: formName.trim(),
					provider: formProvider,
					model: formModel || null,
					tool_set: null,
					prompt_id: null,
					kind: slot,
					default_config: {},
				},
			});
			onCreated?.(created);
			onSelect(created.id);
			open = false;
		} catch (e) {
			formError = humanizeApiError(e);
			logErr("AgentPicker.create", "failed", e);
		} finally {
			formSubmitting = false;
		}
	}

	function cancelForm() {
		mode = "list";
		formError = null;
	}
</script>

<Popover.Root bind:open>
	<Popover.Trigger
		class="ap-trigger"
		data-testid={testId}
		data-slot={slot}
		disabled={disabled}
	>
		<span class="trigger-label" class:placeholder={!selected}>{triggerLabel}</span>
		<svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">
			<path d="M2 3.5 L5 7 L8 3.5" fill="none" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round" />
		</svg>
	</Popover.Trigger>
	<Popover.Content
		class="panel"
		side="bottom"
		align="start"
		sideOffset={4}
		data-testid={testId ? `${testId}-panel` : undefined}
	>
		{#if mode === "list"}
			<div class="search-row">
				<svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true" class="search-icon">
					<circle cx="4" cy="4" r="2.5" fill="none" stroke="currentColor" stroke-width="1.2" />
					<path d="M6 6 L8.5 8.5" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" />
				</svg>
				<!-- svelte-ignore a11y_autofocus -->
				<input
					type="text"
					bind:value={query}
					onkeydown={onInputKey}
					placeholder={`search ${slot} agents…`}
					class="search-input"
					data-testid={testId ? `${testId}-search` : undefined}
					autofocus
				/>
			</div>
			<ul class="rows" data-testid={testId ? `${testId}-rows` : undefined}>
				{#each filtered as a, i (a.id)}
					<li>
						<button
							type="button"
							class="row"
							class:on={i === activeIndex}
							class:selected={a.id === value}
							onmouseenter={() => (activeIndex = i)}
							onclick={() => pickRow(i)}
							data-testid={testId ? `${testId}-row` : undefined}
							data-agent-id={a.id}
						>
							<span class="row-name">{a.name}</span>
							<span class="row-meta">{a.model ?? a.provider}</span>
						</button>
					</li>
				{/each}
				{#if filtered.length === 0 && !showCreateRow}
					<li class="empty">no {slot} agents — type to create one</li>
				{/if}
				{#if showCreateRow}
					<li class="sep" aria-hidden="true"></li>
					<li>
						<button
							type="button"
							class="row create-row"
							class:on={activeIndex === filtered.length}
							onmouseenter={() => (activeIndex = filtered.length)}
							onclick={() => pickRow(filtered.length)}
							data-testid={testId ? `${testId}-create` : undefined}
						>
							<span class="row-name">
								{query.trim() ? `+ create ${slot} agent` : `+ new ${slot} agent`}
							</span>
							{#if query.trim()}
								<span class="row-meta">"{query.trim()}"</span>
							{/if}
						</button>
					</li>
				{/if}
			</ul>
		{:else}
			<form class="form" onsubmit={(e) => { e.preventDefault(); submitForm(); }}>
				<div class="form-header">new {slot} agent</div>
				<label class="field">
					<span class="field-label">name</span>
					<Input
						bind:value={formName}
						data-testid={testId ? `${testId}-form-name` : undefined}
						placeholder={slot === "orchestrator" ? "orch-gpt-4o-mini" : "solver-gpt-4o-mini"}
					/>
				</label>
				<div class="field-row">
					<label class="field">
						<span class="field-label">provider</span>
						<select
							bind:value={formProvider}
							class="select"
							data-testid={testId ? `${testId}-form-provider` : undefined}
						>
							{#each PROVIDERS as p (p)}<option value={p}>{p}</option>{/each}
						</select>
					</label>
					<label class="field">
						<span class="field-label">model{#if !formModelRequired} (optional){/if}</span>
						{#if formProvider === "fake"}
							<Input value="(none)" disabled />
						{:else if formProviderModels.length === 0}
							<Input value="(loading…)" disabled />
						{:else}
							<select
								bind:value={formModel}
								class="select"
								data-testid={testId ? `${testId}-form-model` : undefined}
							>
								{#each formProviderModels as m (m.id)}
									<option value={m.id}>{m.id}</option>
								{/each}
							</select>
						{/if}
					</label>
				</div>
				{#if formError}
					<p class="form-err" data-testid={testId ? `${testId}-form-error` : undefined}>{formError}</p>
				{/if}
				<div class="form-ctas">
					<Button variant="outline" type="button" onclick={cancelForm} disabled={formSubmitting}>cancel</Button>
					<Button
						type="submit"
						disabled={!formCanSubmit}
						data-testid={testId ? `${testId}-form-submit` : undefined}
					>{formSubmitting ? "creating…" : "create & select"}</Button>
				</div>
			</form>
		{/if}
	</Popover.Content>
</Popover.Root>

<style>
	:global([data-testid$="-panel"].panel) {
		width: 320px;
		padding: 0;
		background: var(--surface-1);
		border: 1px solid var(--border-element);
		border-radius: 6px;
		box-shadow: 0 8px 24px rgb(0 0 0 / 0.35);
		font-family: "JetBrains Mono", ui-monospace, monospace;
		font-size: 11px;
	}
	:global(button.ap-trigger) {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 6px;
		width: 100%;
		height: 28px;
		padding: 0 8px;
		background: transparent;
		border: 1px solid var(--border-element);
		border-radius: 4px;
		color: var(--text-primary);
		font-family: "JetBrains Mono", ui-monospace, monospace;
		font-size: 11px;
		text-align: left;
		cursor: pointer;
	}
	:global(button.ap-trigger:hover:not(:disabled)) { background: var(--surface-2); }
	:global(button.ap-trigger:disabled) { opacity: 0.5; cursor: not-allowed; }
	:global(button.ap-trigger:focus-visible) { outline: 1px solid var(--accent); outline-offset: -1px; }
	.trigger-label { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
	.trigger-label.placeholder { color: var(--text-muted); }

	.search-row {
		display: flex;
		align-items: center;
		gap: 6px;
		padding: 8px;
		border-bottom: 1px solid var(--border-soft);
	}
	.search-icon { color: var(--text-muted); flex-shrink: 0; }
	.search-input {
		flex: 1 1 auto;
		background: transparent;
		border: 0;
		outline: 0;
		padding: 0;
		color: var(--text-primary);
		font-family: inherit;
		font-size: 11px;
	}
	.search-input::placeholder { color: var(--text-muted); }

	.rows {
		list-style: none;
		margin: 0;
		padding: 4px;
		max-height: 220px;
		overflow-y: auto;
	}
	.row {
		display: flex;
		align-items: baseline;
		justify-content: space-between;
		gap: 12px;
		width: 100%;
		padding: 5px 8px;
		background: transparent;
		border: 0;
		border-radius: 3px;
		color: var(--text-primary);
		font-family: inherit;
		font-size: 11px;
		text-align: left;
		cursor: pointer;
	}
	.row.on { background: var(--surface-2); }
	.row.selected .row-name { color: var(--accent); }
	.row-name { flex: 1 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
	.row-meta { flex-shrink: 0; color: var(--text-muted); font-size: 10px; }

	.create-row .row-name { color: var(--accent); }

	.sep {
		list-style: none;
		height: 1px;
		margin: 4px 0;
		background: var(--border-soft);
	}
	.empty {
		list-style: none;
		padding: 12px 8px;
		color: var(--text-muted);
		font-size: 10.5px;
		text-align: center;
	}

	.form { display: grid; gap: 8px; padding: 10px; }
	.form-header {
		color: var(--text-muted);
		font-size: 10.5px;
		text-transform: lowercase;
		letter-spacing: 0.04em;
		padding-bottom: 4px;
		border-bottom: 1px solid var(--border-soft);
	}
	.field { display: grid; gap: 3px; }
	.field-label { color: var(--text-muted); font-size: 10.5px; }
	.field-row { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
	.select {
		height: 28px;
		padding: 0 6px;
		background: var(--surface-1);
		border: 1px solid var(--border-element);
		border-radius: 4px;
		color: var(--text-primary);
		font-family: inherit;
		font-size: 11px;
	}
	.form-err { color: var(--status-error); font-size: 10.5px; margin: 0; }
	.form-ctas { display: flex; justify-content: flex-end; gap: 6px; padding-top: 4px; }
</style>
