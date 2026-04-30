<script lang="ts">
	// Modal launched from a version row's "+ Evolve" action. Mirrors
	// LauncherDialog/NewWorkspaceDialog shape: bits-ui Dialog driven
	// by `ui.evolveDialogOpen`. Cost budget is required (no default)
	// per the observability plan — accidentally launching with $0 or
	// some "sensible" default is a real-money trap.
	import * as Dialog from "$lib/components/ui/dialog";
	import { Button } from "$lib/components/ui/button";
	import { Input } from "$lib/components/ui/input";
	import AgentPicker from "$lib/components/ui/agent-picker/AgentPicker.svelte";
	import { agentStore } from "$lib/assets/AgentStore";
	import { evolutionStore } from "$lib/assets/EvolutionStore";
	import { humanizeApiError, type Agent } from "$lib/api";
	import { ui } from "$lib/stores/ui.svelte";
	import { log, logErr } from "$lib/debug";

	let agents = $state<Agent[]>([]);
	let loadingAgents = $state(false);
	let agentsError = $state<string | null>(null);

	let orchestratorAgentId = $state<string>("");
	let solverAgentId = $state<string>("");
	let iterationBudget = $state<number>(5);
	let costBudget = $state<string>(""); // string so we can detect blank
	let scoreTarget = $state<string>("");

	let submitting = $state(false);
	let error = $state<string | null>(null);

	function onAgentCreated(a: Agent) {
		agents = [...agents, a];
	}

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

	$effect(() => {
		// Reactive deps the effect must re-run on:
		const open = ui.evolveDialogOpen;
		const ws = ui.evolvePrefill?.workspace ?? ui.selectedWorkspaceId;
		if (!open) return;

		// Reset state on open / workspace change. Without this, a stale
		// orchestratorAgentId/solverAgentId from a prior workspace would
		// be submitted against the new workspace and 404 on agent
		// lookup. The reset MUST run before the in-flight fetch so a
		// laggy old fetch doesn't repopulate the new dialog.
		orchestratorAgentId = "";
		solverAgentId = "";
		iterationBudget = 5;
		costBudget = "";
		scoreTarget = "";
		error = null;
		submitting = false;
		agents = [];

		if (!ws) return;
		// Cancel-on-workspace-change guard. The async fetch could
		// resolve after the user has switched workspaces (the Pydantic
		// model would still 404 server-side, but pre-filling the form
		// with the wrong workspace's agents is a worse UX than empty).
		let cancelled = false;
		loadingAgents = true;
		agentsError = null;
		agentStore
			.list({ workspace: ws })
			.then((rows) => {
				if (cancelled) return;
				agents = rows;
				const orch = rows.find((a) => a.kind === "orchestrator");
				if (orch) orchestratorAgentId = orch.id;
				const solver = rows.find((a) => a.kind !== "orchestrator");
				if (solver) solverAgentId = solver.id;
			})
			.catch((e) => {
				if (cancelled) return;
				agentsError = humanizeApiError(e);
			})
			.finally(() => {
				if (!cancelled) loadingAgents = false;
			});
		return () => {
			cancelled = true;
		};
	});

	async function onSubmit() {
		const ws = ui.evolvePrefill?.workspace ?? ui.selectedWorkspaceId;
		const promptId = ui.evolvePrefill?.prompt_id;
		if (!ws || !promptId) {
			error = "no prompt selected";
			return;
		}
		if (!orchestratorAgentId) {
			error = "pick an orchestrator agent";
			return;
		}
		if (!solverAgentId) {
			error = "pick a solver agent";
			return;
		}
		if (parsedCost === null) {
			error = "cost budget must be > 0";
			return;
		}
		if (iterationBudget <= 0) {
			error = "iteration budget must be > 0";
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
				cost_budget_usd: parsedCost!,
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
	<Dialog.Content class="sm:max-w-lg" data-testid="evolve-dialog">
		<Dialog.Header>
			<Dialog.Title>Hire a coach to improve this prompt</Dialog.Title>
			<Dialog.Description class="text-xs text-muted-foreground" data-testid="evolve-prompt-name">
				{#if ui.evolvePrefill?.prompt_name}
					An orchestrator agent will rewrite <span class="text-foreground">{ui.evolvePrefill.prompt_name}</span>
					iteration by iteration, scored by a solver, until it hits your budget or score target.
				{:else}
					An orchestrator agent will rewrite this prompt iteration by iteration,
					scored by a solver, until it hits your budget or score target.
				{/if}
			</Dialog.Description>
		</Dialog.Header>

		<div class="grid gap-4">
			{#if loadingAgents}
				<p class="text-xs text-muted-foreground">Loading agents…</p>
			{:else if agentsError}
				<p class="text-xs text-destructive">{agentsError}</p>
			{:else}
				<!-- Section 1 — Who does the work. Two roles, side-by-side
				     because they're paired and read as one decision. -->
				<section class="grid gap-2">
					<h3 class="section-title">Who runs the loop</h3>
					<div class="grid grid-cols-2 gap-3">
						<label class="field">
							<span class="field-label">Coach</span>
							<AgentPicker
								slot="orchestrator"
								value={orchestratorAgentId}
								{agents}
								workspace={dialogWorkspace}
								disabled={submitting}
								testId="evolve-orchestrator"
								onSelect={(id) => (orchestratorAgentId = id)}
								onCreated={onAgentCreated}
							/>
							<span class="field-hint">rewrites the prompt</span>
						</label>
						<label class="field">
							<span class="field-label">Solver</span>
							<AgentPicker
								slot="solver"
								value={solverAgentId}
								{agents}
								workspace={dialogWorkspace}
								disabled={submitting}
								testId="evolve-solver"
								onSelect={(id) => (solverAgentId = id)}
								onCreated={onAgentCreated}
							/>
							<span class="field-hint">runs the prompt, gives a score</span>
						</label>
					</div>
				</section>

				<!-- Section 2 — Budget. Three numeric fields in one row.
				     Cost cap is the only required one; iterations defaults
				     to 5 and score target is optional. -->
				<section class="grid gap-2">
					<h3 class="section-title">When the loop should stop</h3>
					<div class="grid grid-cols-3 gap-3">
						<label class="field">
							<span class="field-label">Iterations</span>
							<Input
								type="number"
								min="1"
								max="100"
								bind:value={iterationBudget}
								disabled={submitting}
								data-testid="evolve-iter-budget"
							/>
							<span class="field-hint">max rewrite cycles</span>
						</label>
						<label class="field">
							<span class="field-label">Cost cap (USD) <span class="req">*</span></span>
							<Input
								type="number"
								step="0.001"
								min="0.001"
								placeholder="0.50"
								bind:value={costBudget}
								disabled={submitting}
								data-testid="evolve-cost-budget"
							/>
							<span class="field-hint">stops when spend hits this</span>
						</label>
						<label class="field">
							<span class="field-label">Score target</span>
							<Input
								type="number"
								step="0.01"
								min="0"
								max="1"
								placeholder="—"
								bind:value={scoreTarget}
								disabled={submitting}
								data-testid="evolve-score-target"
							/>
							<span class="field-hint">stop early if reached (0–1)</span>
						</label>
					</div>
					<p class="footnote">
						You can hit STOP-ALL in the top bar at any time.
					</p>
				</section>

				{#if error}
					<p class="text-xs text-destructive" data-testid="evolve-error">{error}</p>
				{/if}
			{/if}
		</div>

		<Dialog.Footer>
			<Button
				variant="outline"
				onclick={onCancel}
				data-testid="evolve-cancel"
			>Cancel</Button>
			<Button
				onclick={onSubmit}
				disabled={submitting ||
					loadingAgents ||
					parsedCost === null ||
					!orchestratorAgentId ||
					!solverAgentId}
				title={submitting ? "Starting…" :
					loadingAgents ? "Loading agents…" :
					!orchestratorAgentId ? "Pick a coach" :
					!solverAgentId ? "Pick a solver" :
					parsedCost === null ? "Set a cost cap (> $0)" : ""}
				data-testid="evolve-submit"
			>{submitting ? "Starting…" : "Hire & start"}</Button>
		</Dialog.Footer>
	</Dialog.Content>
</Dialog.Root>

<style>
	.section-title {
		margin: 0;
		font-family: var(--font-mono);
		font-size: 10.5px;
		text-transform: lowercase;
		letter-spacing: 0.04em;
		color: var(--text-muted);
	}
	.field {
		display: grid;
		gap: 4px;
		min-width: 0;
	}
	.field-label {
		font-size: 11px;
		color: var(--text-secondary);
	}
	.field-hint {
		font-size: 10px;
		color: var(--text-muted);
		line-height: 1.3;
	}
	.req { color: var(--status-error); margin-left: 1px; }
	.footnote {
		margin: 0;
		padding: 6px 8px;
		font-size: 10.5px;
		color: var(--text-muted);
		line-height: 1.4;
		border-left: 2px solid var(--border-soft);
	}
</style>
