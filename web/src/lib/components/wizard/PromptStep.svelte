<script lang="ts">
	import { Button } from "$lib/components/ui/button";
	import { Input } from "$lib/components/ui/input";
	import type { Prompt, PromptListItem } from "$lib/api";
	import { promptStore } from "$lib/assets/PromptStore";
	import { ui } from "$lib/stores/ui.svelte";
	import { untrack } from "svelte";

	interface Props {
		prompts: PromptListItem[];
		// Notify the host wizard that a prompt is now committed (created or
		// picked). The host advances the step / closes the dialog based on
		// which CTA the user clicked.
		onCommit: (args: { prompt_id: string; prompt_version_id?: string; advance: boolean }) => void;
	}
	let { prompts, onCommit }: Props = $props();

	// `prompts` arrives async from the parent — at mount it's []. We can't
	// pin `mode`/`pickedId` from the initial value or the dropdown sits
	// empty forever. Both seed reactively from $effects below; the user's
	// explicit mode-tab click and engagement with the write fields are
	// tracked so the auto-seeding never yanks half-typed work away.
	let mode = $state<"pick" | "write">("write");
	let pickedId = $state<string>("");
	// Template defaults so first-time users land on a ready-to-use form
	// and can click Continue immediately without typing anything.
	const BODY_DEFAULT = "You are a Rubik's cube solver. Use the tools to scramble and solve the cube.";
	const NAME_DEFAULT = "solve-cube-basic";
	let body = $state<string>(ui.wizardDraft.prompt_body ?? BODY_DEFAULT);
	let name = $state<string>(ui.wizardDraft.prompt_name ?? NAME_DEFAULT);
	let submitting = $state(false);
	let error = $state<string | null>(null);
	// True once the user has clicked a mode tab OR focused a write field.
	// While false, the mode-default $effect is allowed to flip the wizard
	// into "pick" once the prompts list has arrived.
	// Check wizardDraft directly so pre-filled template defaults don't
	// count as engagement — returning users still auto-switch to "pick".
	let userEngaged = $state(Boolean(ui.wizardDraft.prompt_body || ui.wizardDraft.prompt_name));

	// Smart default for the picker: prefer the prompt the user was just
	// looking at (URL/inspector hand-off), else the most recently created
	// one (the one they likely just iterated on), else the first listed.
	// `created_ns` is monotonic so newest-first is a stable order.
	const defaultPickedId = $derived.by<string>(() => {
		if (ui.activePromptId && prompts.some((p) => p.id === ui.activePromptId)) {
			return ui.activePromptId;
		}
		if (prompts.length === 0) return "";
		let best = prompts[0];
		for (const p of prompts) {
			if ((p.created_ns ?? 0) > (best.created_ns ?? 0)) best = p;
		}
		return best.id;
	});

	$effect(() => {
		// Re-seed whenever the current pick is missing or no longer in
		// the list (workspace switch, prompt deletion mid-flow).
		if (!pickedId || !prompts.some((p) => p.id === pickedId)) {
			pickedId = defaultPickedId;
		}
	});

	$effect(() => {
		// Default to "pick" once the prompts list has any entries, but
		// only while the user hasn't engaged — once they've touched a
		// tab or focused a write field, their choice is durable.
		if (userEngaged) return;
		mode = prompts.length > 0 ? "pick" : "write";
	});

	function selectMode(m: "pick" | "write") {
		mode = m;
		userEngaged = true;
	}
	function markEngaged() { userEngaged = true; }

	// Per-field touched tracking — only show field errors once the user
	// has interacted with the field (focused + blurred). Avoids screaming
	// at the user the moment the wizard opens.
	let touchedBody = $state(false);
	let touchedName = $state(false);

	$effect(() => {
		// Track local state only — read body/name but NOT
		// ui.wizardDraft (would self-loop). `untrack` reads the current
		// draft once without subscribing the effect to changes in it.
		void body; void name;
		untrack(() => {
			ui.wizardDraft = { ...ui.wizardDraft, prompt_body: body, prompt_name: name };
		});
	});

	const bodyMissing = $derived(mode === "write" && !body.trim());
	const nameMissing = $derived(mode === "write" && !name.trim());
	const pickMissing = $derived(mode === "pick" && !pickedId);
	const canCommit = $derived(!submitting && !bodyMissing && !nameMissing && !pickMissing);

	async function commit(advance: boolean) {
		// Belt-and-braces — also touches all fields so any field-level
		// errors light up if the user managed to click a disabled button
		// via keyboard nav.
		if (mode === "write") { touchedBody = true; touchedName = true; }
		if (!canCommit) return;
		submitting = true;
		error = null;
		try {
			let p: Prompt | null = null;
			let prompt_id: string | undefined;
			let prompt_version_id: string | undefined;
			if (mode === "pick") {
				prompt_id = pickedId;
			} else {
				const ws = ui.selectedWorkspaceId ?? "default";
				p = await promptStore.put({ workspace: ws, prompt: { name, body } });
				prompt_id = p.id;
				prompt_version_id = p.head_version_id;
				ui.bumpReload();
			}
			ui.activePromptId = prompt_id;
			if (prompt_version_id) ui.activePromptVersionId = prompt_version_id;
			onCommit({ prompt_id: prompt_id!, prompt_version_id, advance });
		} catch (e) {
			error = (e as Error).message;
		} finally {
			submitting = false;
		}
	}
</script>

<div class="step-body" data-testid="wizard-step-prompt">
	<div class="mode-tabs" role="tablist" aria-label="Prompt source">
		<button
			type="button"
			role="tab"
			class="mode-tab"
			class:on={mode === "pick"}
			aria-selected={mode === "pick"}
			onclick={() => selectMode("pick")}
			data-testid="wizard-prompt-mode-pick"
			disabled={prompts.length === 0}
		>pick existing{#if prompts.length === 0} (none yet){/if}</button>
		<button
			type="button"
			role="tab"
			class="mode-tab"
			class:on={mode === "write"}
			aria-selected={mode === "write"}
			onclick={() => selectMode("write")}
			data-testid="wizard-prompt-mode-write"
		>write new</button>
	</div>

	{#if mode === "write"}
		<label class="grid gap-1">
			<span class="text-muted-foreground">Body <span class="req">*</span></span>
			<textarea
				bind:value={body}
				rows="6"
				class="border-border bg-background rounded-md border px-2 py-1 font-mono text-xs"
				class:invalid={touchedBody && bodyMissing}
				data-testid="wizard-prompt-body"
				placeholder="You are a Rubik's cube solver. Use the tools..."
				onfocus={markEngaged}
				onblur={() => (touchedBody = true)}
			></textarea>
			{#if touchedBody && bodyMissing}<span class="field-err">Prompt body can't be empty.</span>{/if}
		</label>
		<label class="grid gap-1">
			<span class="text-muted-foreground">Name <span class="req">*</span></span>
			<Input
				bind:value={name}
				data-testid="wizard-prompt-name"
				placeholder="solve-cube-basic"
				onfocus={markEngaged}
				onblur={() => (touchedName = true)}
			/>
			{#if touchedName && nameMissing}<span class="field-err">Give the prompt a name.</span>{/if}
		</label>
	{:else}
		<label class="grid gap-1">
			<span class="text-muted-foreground">Prompt</span>
			<select
				bind:value={pickedId}
				class="border-input bg-background h-8 rounded-md border px-2 text-xs"
				data-testid="wizard-prompt-pick"
			>
				{#each prompts as p (p.id)}
					<option value={p.id}>{p.name} v{p.version}</option>
				{/each}
			</select>
		</label>
	{/if}

	{#if error}<p class="err" data-testid="wizard-prompt-error">{error}</p>{/if}

	<p class="next-hint">Next · pick the agent that will run this prompt.</p>

	<div class="ctas">
		<button
			type="button"
			class="off-ramp"
			onclick={() => commit(false)}
			disabled={!canCommit}
			data-testid="wizard-prompt-save-exit"
		>
			{mode === "write" ? "save without continuing" : "use this prompt without continuing"}
		</button>
		<Button onclick={() => commit(true)} disabled={!canCommit} data-testid="wizard-prompt-continue">
			Continue →
		</Button>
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
	.invalid { border-color: var(--status-error) !important; }
	.field-err { color: var(--status-error); font-size: 10.5px; }
	.err { color: var(--status-error); font-size: 11px; }
	.next-hint { color: var(--text-muted); font-size: 10.5px; padding-top: 2px; border-top: 1px solid var(--border-soft); margin: 4px 0 0; }
	.ctas { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-top: 4px; }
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
