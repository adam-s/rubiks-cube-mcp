<script lang="ts">
	import { Button } from "$lib/components/ui/button";
	import { Input } from "$lib/components/ui/input";
	import AgentPicker from "$lib/components/ui/agent-picker/AgentPicker.svelte";
	import type { Agent, LaunchSpec, PromptListItem } from "$lib/api";
	import { humanizeApiError } from "$lib/api";
	import { agentStore } from "$lib/assets/AgentStore";
	import { evolutionStore } from "$lib/assets/EvolutionStore";
	import { runStore } from "$lib/assets/RunStore";
	import { ui, type WizardRunMode } from "$lib/stores/ui.svelte";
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

	// ── Mode pick ─────────────────────────────────────────────────────
	// The terminal step forks: "run-once" (existing single-launch path)
	// or "hire" (treat the agent as a coach and spawn an evolution loop).
	// Default mirrors the agent's kind — picking an orchestrator agent
	// in step 2 is a strong signal the user wants to hire it; picking a
	// solver agent is a strong signal they want to run it once.
	let mode = $state<WizardRunMode>(
		ui.wizardDraft.run_mode ??
			(agent?.kind === "orchestrator" ? "hire" : "run-once"),
	);
	$effect(() => {
		// Persist mode picks across step navigation. `untrack` keeps this
		// from forming a self-feeding loop with the writes below.
		const m = mode;
		untrack(() => {
			ui.wizardDraft = { ...ui.wizardDraft, run_mode: m };
		});
	});

	// Solver-companion picker (hire mode only). Loads on step mount so
	// the dropdown is ready when the user toggles into hire mode.
	let workspaceAgents = $state<Agent[]>([]);
	$effect(() => {
		const ws = ui.selectedWorkspaceId;
		if (!ws) return;
		let cancelled = false;
		agentStore
			.list({ workspace: ws })
			.then((rows) => {
				if (!cancelled) workspaceAgents = rows;
			})
			.catch(() => {
				/* non-fatal — hire mode just shows an empty solver list */
			});
		return () => {
			cancelled = true;
		};
	});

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
	const canLaunchOnce = $derived(
		mode === "run-once" && !submitting && !!agent && !!prompt && turnsValid && budgetValid,
	);

	let touchedTurns = $state(false);
	let touchedBudget = $state(false);

	// ── Hire-mode state ────────────────────────────────────────────────
	// When the agent in step 2 is itself an orchestrator, lock it into
	// the orchestrator slot; otherwise let the user pick from the
	// workspace's orchestrators. The solver companion is always picked
	// here (the wizard's step 2 only commits ONE agent — the second one
	// is paired in this terminal step).
	const orchestratorAgents = $derived(
		workspaceAgents.filter((a) => a.kind === "orchestrator"),
	);
	const solverAgents = $derived(
		workspaceAgents.filter((a) => a.kind !== "orchestrator"),
	);

	let hireOrchestratorId = $state<string>(
		ui.wizardDraft.hire_orchestrator_agent_id ?? "",
	);
	let hireSolverId = $state<string>(
		ui.wizardDraft.hire_solver_agent_id ?? "",
	);
	let hireIterBudget = $state<number>(
		ui.wizardDraft.hire_iteration_budget ?? 5,
	);
	let hireCostBudget = $state<string>(
		ui.wizardDraft.hire_cost_budget_usd != null
			? String(ui.wizardDraft.hire_cost_budget_usd)
			: "0.50",
	);
	let hireScoreTarget = $state<string>(
		ui.wizardDraft.hire_score_target != null
			? String(ui.wizardDraft.hire_score_target)
			: "",
	);
	let hireDefaultsApplied = false;
	$effect(() => {
		// Seed defaults once the workspace agents and the picked agent
		// are known. The picked agent slots into whichever role its
		// kind matches; the other role defaults to the workspace's
		// first agent of the right kind.
		if (hireDefaultsApplied) return;
		if (!agent || workspaceAgents.length === 0) return;
		hireDefaultsApplied = true;
		if (!hireOrchestratorId) {
			if (agent.kind === "orchestrator") hireOrchestratorId = agent.id;
			else if (orchestratorAgents.length > 0) hireOrchestratorId = orchestratorAgents[0].id;
		}
		if (!hireSolverId) {
			if (agent.kind !== "orchestrator") hireSolverId = agent.id;
			else if (solverAgents.length > 0) hireSolverId = solverAgents[0].id;
		}
	});

	$effect(() => {
		// Persist hire-mode values across step navigation.
		void hireOrchestratorId;
		void hireSolverId;
		void hireIterBudget;
		void hireCostBudget;
		void hireScoreTarget;
		untrack(() => {
			const cb = parseFloat(hireCostBudget);
			const st = hireScoreTarget.trim() ? parseFloat(hireScoreTarget) : null;
			ui.wizardDraft = {
				...ui.wizardDraft,
				hire_orchestrator_agent_id: hireOrchestratorId || undefined,
				hire_solver_agent_id: hireSolverId || undefined,
				hire_iteration_budget: hireIterBudget,
				hire_cost_budget_usd: Number.isFinite(cb) && cb > 0 ? cb : undefined,
				hire_score_target: st,
			};
		});
	});

	const hireCostValid = $derived.by(() => {
		const v = parseFloat(hireCostBudget);
		return Number.isFinite(v) && v > 0;
	});
	const hireScoreValid = $derived.by(() => {
		if (!hireScoreTarget.trim()) return true;
		const v = parseFloat(hireScoreTarget);
		return Number.isFinite(v) && v >= 0 && v <= 1;
	});
	const canLaunchHire = $derived(
		mode === "hire" &&
			!submitting &&
			!!prompt &&
			!!hireOrchestratorId &&
			!!hireSolverId &&
			hireOrchestratorId !== hireSolverId &&
			hireIterBudget > 0 &&
			hireCostValid &&
			hireScoreValid,
	);
	const canLaunch = $derived(canLaunchOnce || canLaunchHire);

	async function launch() {
		if (mode === "hire") return launchHire();
		return launchRunOnce();
	}

	async function launchRunOnce() {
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

	async function launchHire() {
		submitting = true;
		error = null;
		try {
			if (!prompt) throw new Error("Missing prompt — go back.");
			const ws = ui.selectedWorkspaceId ?? "default";
			const cost = parseFloat(hireCostBudget);
			const score = hireScoreTarget.trim() ? parseFloat(hireScoreTarget) : null;
			await evolutionStore.start(ws, {
				target_prompt_id: prompt.id,
				orchestrator_agent_id: hireOrchestratorId,
				solver_agent_id: hireSolverId,
				iteration_budget: Math.max(1, Math.floor(Number(hireIterBudget))),
				cost_budget_usd: cost,
				score_target: score,
			});
			// After hiring, drop the user on the prompts view focused on
			// the target prompt. The new CoachColumn will show the loop
			// starting up live.
			ui.viewMode = "prompts";
			ui.activePromptId = prompt.id;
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
		<div class="row"><span class="lbl">Agent</span><span class="val">{agent?.name ?? "—"} · {agent?.provider ?? "—"}{agent?.model ? "/" + agent.model : ""}{agent?.kind ? ` · ${agent.kind}` : ""}</span></div>
	</div>

	<!-- Mode pick. Two cards instead of a tab strip so the choice
	     reads as a fork, not a navigation. The verb on each card is
	     deliberately concrete ("run once" / "hire to improve") rather
	     than the abstract "single / loop" — the user is picking a
	     KIND OF WORK, not a launch mode. -->
	<div class="mode-row" role="radiogroup" aria-label="What kind of work?">
		<button
			type="button"
			class="mode-card"
			class:active={mode === "run-once"}
			role="radio"
			aria-checked={mode === "run-once"}
			onclick={() => (mode = "run-once")}
			data-testid="wizard-mode-run-once"
		>
			<span class="mode-glyph" aria-hidden="true">→</span>
			<span class="mode-title">Run once</span>
			<span class="mode-sub">A single launch with this agent.</span>
		</button>
		<button
			type="button"
			class="mode-card"
			class:active={mode === "hire"}
			role="radio"
			aria-checked={mode === "hire"}
			onclick={() => (mode = "hire")}
			data-testid="wizard-mode-hire"
		>
			<span class="mode-glyph" aria-hidden="true">⟲</span>
			<span class="mode-title">Improve with AI coach</span>
			<span class="mode-sub">A coach rewrites the prompt each iteration, scored by the solver.</span>
		</button>
	</div>

	{#if mode === "run-once"}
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
	{:else}
		<!-- Hire mode: pick a coach + solver companion + budgets. The
		     coach speaks; the solver acts. Defaults follow whichever
		     role the step-2 agent's kind already implies. -->
		<div class="grid grid-cols-2 gap-2">
			<label class="grid gap-1">
				<span class="text-muted-foreground">Coach <span class="req">*</span></span>
				<AgentPicker
					slot="orchestrator"
					value={hireOrchestratorId}
					agents={workspaceAgents}
					workspace={ui.selectedWorkspaceId ?? ""}
					disabled={submitting}
					placeholder="pick or create a coach agent"
					testId="wizard-hire-orchestrator"
					onSelect={(id) => (hireOrchestratorId = id)}
					onCreated={(a) => (workspaceAgents = [...workspaceAgents, a])}
				/>
			</label>
			<label class="grid gap-1">
				<span class="text-muted-foreground">Solver <span class="req">*</span></span>
				<AgentPicker
					slot="solver"
					value={hireSolverId}
					agents={workspaceAgents}
					workspace={ui.selectedWorkspaceId ?? ""}
					disabled={submitting}
					testId="wizard-hire-solver"
					onSelect={(id) => (hireSolverId = id)}
					onCreated={(a) => (workspaceAgents = [...workspaceAgents, a])}
				/>
			</label>
		</div>
		<div class="grid grid-cols-3 gap-2">
			<label class="grid gap-1">
				<span class="text-muted-foreground">Iterations <span class="req">*</span></span>
				<Input
					type="number"
					min="1"
					max="100"
					bind:value={hireIterBudget}
					data-testid="wizard-hire-iter-budget"
				/>
			</label>
			<label class="grid gap-1">
				<span class="text-muted-foreground">Cost cap ($) <span class="req">*</span></span>
				<Input
					type="number"
					step="0.001"
					min="0.001"
					placeholder="0.50"
					bind:value={hireCostBudget}
					data-testid="wizard-hire-cost"
				/>
			</label>
			<label class="grid gap-1">
				<span class="text-muted-foreground">Score target (0–1)</span>
				<Input
					type="number"
					step="0.01"
					min="0"
					max="1"
					placeholder="—"
					bind:value={hireScoreTarget}
					data-testid="wizard-hire-score-target"
				/>
			</label>
		</div>
		<p class="hint">
			The coach will rewrite the prompt up to {hireIterBudget} times, stopping
			when {hireScoreTarget.trim() ? `score reaches ${hireScoreTarget} or ` : ""}cost
			hits the cap. The TopBar STOP-ALL is reachable at any time.
			After starting, you'll land on the Prompts view — each solver run appears
			on the Timeline.
		</p>
	{/if}

	{#if error}<p class="err" data-testid="wizard-run-error">{error}</p>{/if}

	<div class="ctas">
		<Button variant="ghost" onclick={onBack}>← Back</Button>
		<Button onclick={launch} disabled={!canLaunch} data-testid="wizard-run-launch">
			{mode === "hire" ? "Start coaching" : "Launch"}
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

	/* Mode pick: two equal cards. Selected card lights up in accent so
	   the chosen branch reads at a glance. The glyph is intentionally
	   a single character — `→` for run-once (a single arrow into a
	   launch), `"` for hire (the orchestrator speaks). */
	.mode-row {
		display: grid;
		grid-template-columns: 1fr 1fr;
		gap: 8px;
	}
	.mode-card {
		display: grid;
		grid-template-columns: auto 1fr;
		grid-template-rows: auto auto;
		column-gap: 10px;
		row-gap: 2px;
		align-items: center;
		padding: 10px 12px;
		text-align: left;
		background: transparent;
		border: 1px solid var(--border-soft);
		border-radius: 4px;
		color: var(--text-primary);
		cursor: pointer;
		transition: border-color 80ms ease-out, background 80ms ease-out;
	}
	.mode-card:hover { border-color: var(--border-element); }
	.mode-card.active {
		border-color: var(--accent);
		background: var(--accent-soft);
	}
	.mode-glyph {
		grid-row: 1 / span 2;
		font-family: Georgia, "Times New Roman", serif;
		font-size: 24px;
		line-height: 1;
		color: var(--text-secondary);
		opacity: 0.75;
		align-self: center;
	}
	.mode-card.active .mode-glyph { color: var(--accent); opacity: 1; }
	.mode-title {
		font-family: var(--font-mono);
		font-size: 12px;
		text-transform: lowercase;
		letter-spacing: 0.02em;
		color: var(--text-primary);
	}
	.mode-sub {
		font-family: var(--font-sans);
		font-size: 10.5px;
		color: var(--text-muted);
		line-height: 1.3;
	}
	.hint {
		margin: 0;
		padding: 6px 8px;
		font-size: 10.5px;
		color: var(--text-muted);
		line-height: 1.45;
		border-left: 2px solid var(--border-soft);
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
