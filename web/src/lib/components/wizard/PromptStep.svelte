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

	// Default mode: prefer "pick" when there are existing prompts (the
	// common path — most users come back to reuse a prompt). Fall through
	// to "write" only on a fresh workspace, OR when an active prompt is
	// already locked in (then "pick" is the sensible default and we'll
	// auto-seed pickedId below).
	let mode = $state<"pick" | "write">(prompts.length > 0 ? "pick" : "write");
	// Initial picked id: prefer the active prompt (URL/inspector hand-off)
	// if it's in the list, else the first available — no "(pick one)"
	// placeholder, the dropdown is always in a real state.
	let pickedId = $state<string>(
		ui.activePromptId && prompts.some((p) => p.id === ui.activePromptId)
			? ui.activePromptId
			: prompts[0]?.id ?? "",
	);
	let body = $state<string>(ui.wizardDraft.prompt_body ?? "");
	let name = $state<string>(ui.wizardDraft.prompt_name ?? "");
	let tags = $state<string>(ui.wizardDraft.prompt_tags ?? "");
	let submitting = $state(false);
	let error = $state<string | null>(null);

	// Per-field touched tracking — only show field errors once the user
	// has interacted with the field (focused + blurred). Avoids screaming
	// at the user the moment the wizard opens.
	let touchedBody = $state(false);
	let touchedName = $state(false);

	$effect(() => {
		// Track local state only — read body/name/tags but NOT
		// ui.wizardDraft (would self-loop). `untrack` reads the current
		// draft once without subscribing the effect to changes in it.
		void body; void name; void tags;
		untrack(() => {
			ui.wizardDraft = { ...ui.wizardDraft, prompt_body: body, prompt_name: name, prompt_tags: tags };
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
				const t = tags.split(",").map((s) => s.trim()).filter(Boolean);
				p = await promptStore.put({ workspace: ws, prompt: { name, body, tags: t } });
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
			onclick={() => (mode = "pick")}
			data-testid="wizard-prompt-mode-pick"
			disabled={prompts.length === 0}
		>pick existing{#if prompts.length === 0} (none yet){/if}</button>
		<button
			type="button"
			role="tab"
			class="mode-tab"
			class:on={mode === "write"}
			aria-selected={mode === "write"}
			onclick={() => (mode = "write")}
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
				onblur={() => (touchedBody = true)}
			></textarea>
			{#if touchedBody && bodyMissing}<span class="field-err">Prompt body can't be empty.</span>{/if}
		</label>
		<div class="grid grid-cols-2 gap-2">
			<label class="grid gap-1">
				<span class="text-muted-foreground">Name <span class="req">*</span></span>
				<Input
					bind:value={name}
					data-testid="wizard-prompt-name"
					placeholder="solve-cube-basic"
					onblur={() => (touchedName = true)}
				/>
				{#if touchedName && nameMissing}<span class="field-err">Give the prompt a name.</span>{/if}
			</label>
			<label class="grid gap-1">
				<span class="text-muted-foreground">Tags (comma-separated)</span>
				<Input bind:value={tags} placeholder="solver, exploration" />
			</label>
		</div>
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
