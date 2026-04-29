<script lang="ts">
	import { Button } from "$lib/components/ui/button";
	import { Input } from "$lib/components/ui/input";
	import type { Agent, LaunchSpec, PromptListItem } from "$lib/api";
	import { humanizeApiError } from "$lib/api";
	import { runStore } from "$lib/assets/RunStore";
	import { ui } from "$lib/stores/ui.svelte";
	import { untrack } from "svelte";

	interface Props {
		// Locked agent + prompt from prior steps. Both required at this step.
		agent: Agent | null;
		prompt: PromptListItem | null;
		prompt_version_id?: string | null;
		// The actual version number that will launch (resolved by the
		// host wizard from `ui.activePromptVersionId` against the full
		// Prompt). Independent of `prompt.version` (which is the head
		// version) so the summary line shows the *real* target.
		prompt_version_n?: number | null;
		onBack: () => void;
		onLaunched: () => void;
	}
	let { agent, prompt, prompt_version_id, prompt_version_n, onBack, onLaunched }: Props = $props();

	// Initial values come from (in order): existing wizardDraft (so a
	// re-open at this step preserves what the user typed), the agent's
	// default_config, then a hard-coded default. Reading the `agent`
	// prop inside the `$state` initializer would trip
	// `state_referenced_locally` — the prop is stable from the wizard's
	// perspective (RunStep only mounts after agent commit), but the
	// linter doesn't know that, so seed via $effect.
	let maxTurns = $state<number>(ui.wizardDraft.run_max_turns ?? 20);
	let budget = $state<number>(ui.wizardDraft.run_budget ?? 0.05);
	let seed = $state<number | null>(ui.wizardDraft.run_seed ?? 42);
	let fakeScenario = $state<string>(ui.wizardDraft.run_fake_scenario ?? "perfect");
	let submitting = $state(false);
	let error = $state<string | null>(null);
	let defaultsApplied = false;
	$effect(() => {
		if (defaultsApplied || !agent) return;
		defaultsApplied = true;
		// Only seed from agent defaults when the wizardDraft didn't carry
		// a value — preserves user-typed-then-Back behavior.
		if (ui.wizardDraft.run_max_turns == null && typeof agent.default_config?.max_turns === "number") {
			maxTurns = agent.default_config.max_turns as number;
		}
		if (ui.wizardDraft.run_budget == null && typeof agent.default_config?.budget === "number") {
			budget = agent.default_config.budget as number;
		}
	});

	$effect(() => {
		// Track local fields only; read+write `ui.wizardDraft` self-loops.
		void maxTurns; void budget; void seed; void fakeScenario;
		untrack(() => {
			ui.wizardDraft = {
				...ui.wizardDraft,
				run_max_turns: maxTurns,
				run_budget: budget,
				run_seed: seed,
				run_fake_scenario: fakeScenario,
			};
		});
	});

	const isFake = $derived(agent?.provider === "fake");

	const turnsValid = $derived(Number.isFinite(Number(maxTurns)) && Number(maxTurns) > 0);
	const budgetValid = $derived(Number.isFinite(Number(budget)) && Number(budget) > 0);
	const canLaunch = $derived(!submitting && !!agent && !!prompt && turnsValid && budgetValid);

	let touchedTurns = $state(false);
	let touchedBudget = $state(false);

	async function launch() {
		submitting = true;
		error = null;
		try {
			if (!agent || !prompt) throw new Error("Missing agent or prompt — go back.");
			// `<Input type="number" bind:value={...}>` lets the field hold "" or
			// any partial garbage the user typed; coerce + validate before we
			// hand it to the backend (which would otherwise reject or, worse,
			// run the agent unbounded). Defaults match the wizard's UI labels.
			const safeMaxTurns = Number.isFinite(Number(maxTurns)) && Number(maxTurns) > 0 ? Math.floor(Number(maxTurns)) : 20;
			const safeBudget = Number.isFinite(Number(budget)) && Number(budget) > 0 ? Number(budget) : 0.05;
			const safeSeed = Number.isFinite(Number(seed)) ? Math.floor(Number(seed)) : 42;
			const ws = ui.selectedWorkspaceId ?? "default";
			// CRITICAL: provider/model are passed explicitly so they beat the
			// workspace-default precedence in control.py:371-384. Without
			// this, an "openai" agent run on a workspace whose
			// default_provider="fake" silently runs as fake.
			const spec: LaunchSpec = {
				workspace: ws,
				agent_id: agent.id,
				provider: agent.provider,
				model: agent.model ?? null,
				prompt_id: prompt.id,
				prompt_version_id: prompt_version_id ?? null,
				max_turns: safeMaxTurns,
				config_override: { budget_usd: safeBudget },
				fake_seed: safeSeed,
				...(isFake ? { fake_scenario: fakeScenario } : {}),
			};
			const results = await runStore.launch(ws, spec);
			if (results.length > 0) {
				const first = results[0];
				ui.focused = {
					kind: "run",
					id: first.run_id,
					session_id: first.session_id,
					workspace: first.workspace,
				};
				ui.viewMode = "timeline";
				// resetPlaybackOnRunSwitch() runs inside the focused setter
				// (sets playing=false, currentT=null). Start live playback
				// AFTER, so the user sees the cube animating in real time
				// the moment the timeline appears.
				ui.startLivePlayback();
			}
			onLaunched();
		} catch (e) {
			error = humanizeApiError(e);
		} finally {
			submitting = false;
		}
	}
</script>

<div class="step-body" data-testid="wizard-step-run">
	<div class="summary">
		<div class="row"><span class="lbl">Prompt</span><span class="val">{prompt?.name ?? "—"}{prompt ? ` · v${prompt_version_n ?? prompt.version}` : ""}</span></div>
		<div class="row"><span class="lbl">Agent</span><span class="val">{agent?.name ?? "—"} · {agent?.provider ?? "—"}{agent?.model ? "/" + agent.model : ""}</span></div>
	</div>

	<div class="grid grid-cols-3 gap-2">
		<label class="grid gap-1">
			<span class="text-muted-foreground">Max turns <span class="req">*</span></span>
			<Input type="number" bind:value={maxTurns} data-testid="wizard-run-max-turns" onblur={() => (touchedTurns = true)} />
			{#if touchedTurns && !turnsValid}<span class="field-err">Must be &gt; 0.</span>{/if}
		</label>
		<label class="grid gap-1">
			<span class="text-muted-foreground">Budget ($) <span class="req">*</span></span>
			<Input type="number" step="0.01" bind:value={budget} data-testid="wizard-run-budget" onblur={() => (touchedBudget = true)} />
			{#if touchedBudget && !budgetValid}<span class="field-err">Must be &gt; 0.</span>{/if}
		</label>
		<label class="grid gap-1">
			<span class="text-muted-foreground">Seed</span>
			<Input type="number" bind:value={seed} data-testid="wizard-run-seed" />
		</label>
	</div>

	{#if isFake}
		<label class="grid gap-1">
			<span class="text-muted-foreground">Fake scenario</span>
			<select bind:value={fakeScenario} class="border-input bg-background h-8 rounded-md border px-2 text-xs">
				<option value="perfect">perfect</option>
				<option value="hint">hint</option>
				<option value="flail">flail</option>
			</select>
		</label>
	{/if}

	{#if error}<p class="err" data-testid="wizard-run-error">{error}</p>{/if}

	<div class="ctas">
		<Button variant="ghost" onclick={onBack}>← Back</Button>
		<Button onclick={launch} disabled={!canLaunch} data-testid="wizard-run-launch">
			Launch
		</Button>
	</div>
</div>

<style>
	.step-body { display: grid; gap: 10px; }
	.summary {
		display: grid;
		gap: 4px;
		padding: 8px 10px;
		border: 1px solid var(--border-soft);
		border-radius: 4px;
		background: var(--surface-2);
	}
	.summary .row {
		display: grid;
		grid-template-columns: 70px 1fr;
		align-items: center;
		gap: 8px;
		font-size: 11px;
	}
	.summary .lbl { color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.04em; font-size: 10px; }
	.summary .val { color: var(--text-primary); font-family: var(--font-mono); }
	.err { color: var(--status-error); font-size: 11px; }
	.req { color: var(--status-error); margin-left: 1px; }
	.field-err { color: var(--status-error); font-size: 10.5px; }
	.ctas { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-top: 4px; }
</style>
