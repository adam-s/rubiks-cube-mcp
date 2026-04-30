<script lang="ts">
	// Master-detail redesign of EvolveDialog. The dialog used to be a
	// single-column form — pick agent, pick agent, fill three numbers,
	// hit go. The user couldn't see what they were hiring or what they
	// were paying to evolve. New shape:
	//
	//   ┌─ pipeline strip: prompt → coach → solver ⟲ ──┐
	//   ├─ slot rail (left, 200px) ┬ slot detail (right) ┤
	//   │  Coach   summary…         │ PaneHeader + TabStrip + body  │
	//   │  Solver  summary…         │                                │
	//   │  Prompt  summary…         │                                │
	//   │  Budget  summary…         │                                │
	//   └───────────────────────────┴────────────────────────────────┘
	//   STOP-ALL note · Cancel · Hire & start
	//
	// Borrows from Photoshop Layer Style (master-detail), Blender
	// Properties (tab strip per pane), After Effects (read-only source
	// preview for the linked prompt), Logic Pro (pipeline-as-data).
	// Submit + wire shape unchanged from prior version.
	import * as Dialog from "$lib/components/ui/dialog";
	import { Button } from "$lib/components/ui/button";
	import { agentStore } from "$lib/assets/AgentStore";
	import { promptStore } from "$lib/assets/PromptStore";
	import { evolutionStore } from "$lib/assets/EvolutionStore";
	import { humanizeApiError, type Agent, type Prompt, type PromptListItem } from "$lib/api";
	import { ui } from "$lib/stores/ui.svelte";
	import { log, logErr } from "$lib/debug";
	import EvolvePipelineStrip from "./evolve/EvolvePipelineStrip.svelte";
	import EvolveSlotRail, { type SlotId, type Slot } from "./evolve/EvolveSlotRail.svelte";
	import EvolveAgentPane from "./evolve/EvolveAgentPane.svelte";
	import EvolvePromptPane from "./evolve/EvolvePromptPane.svelte";
	import EvolveBudgetPane from "./evolve/EvolveBudgetPane.svelte";

	let agents = $state<Agent[]>([]);
	let prompts = $state<PromptListItem[]>([]);
	let targetPrompt = $state<Prompt | null>(null);
	let coachLinkedPrompt = $state<Prompt | null>(null);
	let solverLinkedPrompt = $state<Prompt | null>(null);

	let loading = $state(false);
	let loadError = $state<string | null>(null);

	let orchestratorAgentId = $state<string>("");
	let solverAgentId = $state<string>("");
	let iterationBudget = $state<number>(5);
	let costBudget = $state<string>("");
	let scoreTarget = $state<string>("");
	let promptVersionId = $state<string | null>(null);

	let activeSlot = $state<SlotId>("coach");
	let coachTab = $state<"overview" | "prompt" | "config">("overview");
	let solverTab = $state<"overview" | "prompt" | "config">("overview");

	let submitting = $state(false);
	let error = $state<string | null>(null);

	const dialogWorkspace = $derived(
		ui.evolvePrefill?.workspace ?? ui.selectedWorkspaceId ?? "",
	);

	const parsedCost = $derived.by(() => {
		const v = parseFloat(costBudget);
		return Number.isFinite(v) && v > 0 ? v : null;
	});
	const parsedScoreTarget = $derived.by(() => {
		if (!scoreTarget.trim()) return null;
		const v = parseFloat(scoreTarget);
		if (!Number.isFinite(v) || v < 0 || v > 1) return null;
		return v;
	});

	const coachAgent = $derived(agents.find((a) => a.id === orchestratorAgentId) ?? null);
	const solverAgent = $derived(agents.find((a) => a.id === solverAgentId) ?? null);

	function onAgentCreated(a: Agent) {
		agents = [...agents, a];
	}

	// ── Initial load on open ──────────────────────────────────────────
	$effect(() => {
		const open = ui.evolveDialogOpen;
		const ws = ui.evolvePrefill?.workspace ?? ui.selectedWorkspaceId;
		const promptId = ui.evolvePrefill?.prompt_id;
		if (!open) return;

		// Reset all state on open / workspace change. Without this, a
		// stale agent id from a prior workspace would submit against the
		// new workspace and 404 on agent lookup. Reset BEFORE the
		// in-flight fetch so a laggy old fetch doesn't repopulate.
		orchestratorAgentId = "";
		solverAgentId = "";
		iterationBudget = 5;
		costBudget = "";
		scoreTarget = "";
		promptVersionId = null;
		activeSlot = "coach";
		coachTab = "overview";
		solverTab = "overview";
		error = null;
		submitting = false;
		agents = [];
		prompts = [];
		targetPrompt = null;
		coachLinkedPrompt = null;
		solverLinkedPrompt = null;

		if (!ws) return;
		let cancelled = false;
		loading = true;
		loadError = null;

		// Three parallel fetches: agents, prompt index, target prompt.
		Promise.all([
			agentStore.list({ workspace: ws }),
			promptStore.list({ workspace: ws }),
			promptId ? promptStore.get(promptId, { workspace: ws }) : Promise.resolve(null),
		])
			.then(([rows, promptList, fullPrompt]) => {
				if (cancelled) return;
				agents = rows;
				prompts = promptList;
				targetPrompt = fullPrompt;

				const orch = rows.find((a) => a.kind === "orchestrator");
				if (orch) orchestratorAgentId = orch.id;
				const solver = rows.find((a) => a.kind !== "orchestrator");
				if (solver) solverAgentId = solver.id;
			})
			.catch((e) => {
				if (cancelled) return;
				loadError = humanizeApiError(e);
			})
			.finally(() => {
				if (!cancelled) loading = false;
			});

		return () => {
			cancelled = true;
		};
	});

	// ── Linked-prompt fetches when agent selection changes ───────────
	// Done lazily so we don't fetch every prompt the workspace has just
	// to show the Prompt sub-tab in Coach/Solver panes.
	$effect(() => {
		const a = coachAgent;
		const ws = dialogWorkspace;
		if (!a || !a.prompt_id || !ws) {
			coachLinkedPrompt = null;
			return;
		}
		// Skip if we already have it.
		if (coachLinkedPrompt?.id === a.prompt_id) return;
		let cancelled = false;
		promptStore.get(a.prompt_id, { workspace: ws }).then((p) => {
			if (!cancelled) coachLinkedPrompt = p;
		}).catch(() => { /* non-fatal — pane shows "loading" */ });
		return () => { cancelled = true; };
	});

	$effect(() => {
		const a = solverAgent;
		const ws = dialogWorkspace;
		if (!a || !a.prompt_id || !ws) {
			solverLinkedPrompt = null;
			return;
		}
		if (solverLinkedPrompt?.id === a.prompt_id) return;
		let cancelled = false;
		promptStore.get(a.prompt_id, { workspace: ws }).then((p) => {
			if (!cancelled) solverLinkedPrompt = p;
		}).catch(() => { /* non-fatal */ });
		return () => { cancelled = true; };
	});

	// ── Slot summaries for the rail ──────────────────────────────────
	const targetVersion = $derived.by(() => {
		if (!targetPrompt) return null;
		const id = promptVersionId ?? targetPrompt.head_version_id;
		return targetPrompt.versions.find((v) => v.id === id) ?? null;
	});

	const slots = $derived<Slot[]>([
		{
			id: "coach",
			label: "Coach",
			summary: coachAgent ? `${coachAgent.name} · ${coachAgent.model ?? coachAgent.provider}` : "—",
			required: true,
			missing: !coachAgent,
		},
		{
			id: "solver",
			label: "Solver",
			summary: solverAgent ? `${solverAgent.name} · ${solverAgent.model ?? solverAgent.provider}` : "—",
			required: true,
			missing: !solverAgent,
		},
		{
			id: "prompt",
			label: "Prompt",
			summary: targetPrompt && targetVersion
				? `${targetPrompt.name} · v${targetVersion.version}${targetVersion.id === targetPrompt.head_version_id ? " (head)" : ""}`
				: "—",
			required: true,
			missing: !targetPrompt,
		},
		{
			id: "budget",
			label: "Budget",
			summary: parsedCost !== null
				? `${iterationBudget} iter${iterationBudget === 1 ? "" : "s"} · $${parsedCost.toFixed(2)}`
				: "cost cap required",
			required: true,
			missing: parsedCost === null,
		},
	]);

	const canSubmit = $derived(
		!submitting &&
			!loading &&
			!!orchestratorAgentId &&
			!!solverAgentId &&
			parsedCost !== null &&
			iterationBudget > 0 &&
			!!ui.evolvePrefill?.prompt_id,
	);

	async function onSubmit() {
		const ws = dialogWorkspace;
		const promptId = ui.evolvePrefill?.prompt_id;
		if (!ws || !promptId) {
			error = "no prompt selected";
			return;
		}
		if (!canSubmit || parsedCost === null) {
			error = "fill the required slots";
			return;
		}
		submitting = true;
		error = null;
		log("EvolveDialog.submit", "start", () => ({
			ws,
			promptId,
			iterationBudget,
			costBudget: parsedCost,
		}));
		try {
			await evolutionStore.start(ws, {
				target_prompt_id: promptId,
				orchestrator_agent_id: orchestratorAgentId,
				solver_agent_id: solverAgentId,
				iteration_budget: iterationBudget,
				cost_budget_usd: parsedCost,
				score_target: parsedScoreTarget,
			});
			ui.evolveDialogOpen = false;
		} catch (e) {
			error = humanizeApiError(e);
			logErr("EvolveDialog.submit", "failed", e);
		} finally {
			submitting = false;
		}
	}

	function onCancel() {
		ui.evolveDialogOpen = false;
	}
</script>

<Dialog.Root
	open={ui.evolveDialogOpen}
	onOpenChange={(v) => (ui.evolveDialogOpen = v)}
>
	<Dialog.Content class="sm:max-w-3xl" data-testid="evolve-dialog">
		<Dialog.Header>
			<Dialog.Title>Hire a coach to improve this prompt</Dialog.Title>
			<Dialog.Description class="text-xs text-muted-foreground" data-testid="evolve-prompt-name">
				{#if ui.evolvePrefill?.prompt_name}
					An orchestrator agent rewrites <span class="text-foreground">{ui.evolvePrefill.prompt_name}</span>
					iteration by iteration, scored by a solver, until it hits your budget or score target.
				{:else}
					Pick a coach + solver, set a budget, and the coach will rewrite the prompt iteration by iteration.
				{/if}
			</Dialog.Description>
		</Dialog.Header>

		<EvolvePipelineStrip prompt={targetPrompt} coach={coachAgent} solver={solverAgent} />

		<div class="body">
			<EvolveSlotRail {slots} activeId={activeSlot} onSelect={(id) => (activeSlot = id)} />

			<div class="detail">
				{#if loading}
					<p class="loading">Loading…</p>
				{:else if loadError}
					<p class="err">{loadError}</p>
				{:else if activeSlot === "coach"}
					<EvolveAgentPane
						slot="orchestrator"
						value={orchestratorAgentId}
						{agents}
						{prompts}
						linkedPrompt={coachLinkedPrompt}
						workspace={dialogWorkspace}
						disabled={submitting}
						activeTab={coachTab}
						onTabSelect={(t) => (coachTab = t)}
						onSelect={(id) => (orchestratorAgentId = id)}
						onCreated={onAgentCreated}
					/>
				{:else if activeSlot === "solver"}
					<EvolveAgentPane
						slot="solver"
						value={solverAgentId}
						{agents}
						{prompts}
						linkedPrompt={solverLinkedPrompt}
						workspace={dialogWorkspace}
						disabled={submitting}
						activeTab={solverTab}
						onTabSelect={(t) => (solverTab = t)}
						onSelect={(id) => (solverAgentId = id)}
						onCreated={onAgentCreated}
					/>
				{:else if activeSlot === "prompt"}
					<EvolvePromptPane
						prompt={targetPrompt}
						versionId={promptVersionId}
						onVersionChange={(id) => (promptVersionId = id)}
					/>
				{:else}
					<EvolveBudgetPane
						{iterationBudget}
						{costBudget}
						{scoreTarget}
						disabled={submitting}
						onIterationBudgetChange={(n) => (iterationBudget = n)}
						onCostBudgetChange={(s) => (costBudget = s)}
						onScoreTargetChange={(s) => (scoreTarget = s)}
					/>
				{/if}
			</div>
		</div>

		{#if error}
			<p class="text-xs text-destructive submit-err" data-testid="evolve-error">{error}</p>
		{/if}

		<Dialog.Footer>
			<Button
				variant="outline"
				onclick={onCancel}
				data-testid="evolve-cancel"
			>Cancel</Button>
			<Button
				onclick={onSubmit}
				disabled={!canSubmit}
				title={submitting ? "Starting…" :
					loading ? "Loading…" :
					!orchestratorAgentId ? "Pick a coach" :
					!solverAgentId ? "Pick a solver" :
					parsedCost === null ? "Set a cost cap (> $0)" : ""}
				data-testid="evolve-submit"
			>{submitting ? "Starting…" : "Hire & start"}</Button>
		</Dialog.Footer>
	</Dialog.Content>
</Dialog.Root>

<style>
	.body {
		display: flex;
		min-height: 360px;
		max-height: min(60vh, 520px);
		border: 1px solid var(--border-soft);
		border-radius: 4px;
		overflow: hidden;
		background: var(--surface-1);
	}
	.detail {
		flex: 1 1 auto;
		display: flex;
		min-width: 0;
		min-height: 0;
	}
	.loading, .err {
		margin: 0;
		padding: 16px;
		font-size: 11px;
	}
	.loading { color: var(--text-muted); }
	.err { color: var(--status-error); }
	.submit-err { margin: 0; padding: 0 4px; }
</style>
