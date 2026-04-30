<script lang="ts">
	// Modal launched from a version row's "+ Evolve" action. Mirrors
	// LauncherDialog/NewWorkspaceDialog shape: bits-ui Dialog driven
	// by `ui.evolveDialogOpen`. Cost budget is required (no default)
	// per the observability plan — accidentally launching with $0 or
	// some "sensible" default is a real-money trap.
	import * as Dialog from "$lib/components/ui/dialog";
	import { Button } from "$lib/components/ui/button";
	import { Input } from "$lib/components/ui/input";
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

	const orchestratorAgents = $derived(
		agents.filter((a) => a.kind === "orchestrator"),
	);
	const solverAgents = $derived(
		agents.filter((a) => a.kind !== "orchestrator"),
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
	<Dialog.Content class="sm:max-w-sm" data-testid="evolve-dialog">
		<Dialog.Header>
			<Dialog.Title>Evolve prompt</Dialog.Title>
			{#if ui.evolvePrefill?.prompt_name}
				<Dialog.Description class="text-xs text-muted-foreground truncate" data-testid="evolve-prompt-name">
					{ui.evolvePrefill.prompt_name}
				</Dialog.Description>
			{/if}
		</Dialog.Header>

		<div class="grid gap-3 text-xs">
			{#if loadingAgents}
				<p class="text-muted-foreground">Loading agents…</p>
			{:else if agentsError}
				<p class="text-destructive">{agentsError}</p>
			{:else if agents.length === 0}
				<div class="rounded border border-border bg-muted/30 p-3 grid gap-2" data-testid="evolve-no-agents">
					<p class="text-muted-foreground">No agents yet. You need at least one orchestrator and one solver agent to start an evolution loop.</p>
					<button
						type="button"
						class="text-primary hover:underline text-left"
						data-testid="evolve-go-library"
						onclick={() => { ui.sidebarTab = "library"; ui.evolveDialogOpen = false; }}
					>Open Library to create agents →</button>
				</div>
			{:else}
				<label class="grid gap-1">
					<span class="text-muted-foreground">orchestrator agent</span>
					<select
						bind:value={orchestratorAgentId}
						disabled={submitting}
						data-testid="evolve-orchestrator"
						class="rounded border border-border bg-transparent px-2 py-1"
					>
						{#if orchestratorAgents.length === 0}
							<option value="" disabled>(no orchestrator agents)</option>
						{:else}
							{#each orchestratorAgents as a (a.id)}
								<option value={a.id}>{a.name} · {a.model ?? a.provider}</option>
							{/each}
						{/if}
					</select>
					{#if orchestratorAgents.length === 0}
						<button
							type="button"
							class="text-primary hover:underline text-left"
							data-testid="evolve-create-orchestrator"
							onclick={() => { ui.sidebarTab = "library"; ui.evolveDialogOpen = false; }}
						>Create one in Library →</button>
					{/if}
				</label>
				<label class="grid gap-1">
					<span class="text-muted-foreground">solver agent</span>
					<select
						bind:value={solverAgentId}
						disabled={submitting}
						data-testid="evolve-solver"
						class="rounded border border-border bg-transparent px-2 py-1"
					>
						{#if solverAgents.length === 0}
							<option value="" disabled>(no solver agents)</option>
						{:else}
							{#each solverAgents as a (a.id)}
								<option value={a.id}>{a.name} · {a.model ?? a.provider}</option>
							{/each}
						{/if}
					</select>
					{#if solverAgents.length === 0}
						<button
							type="button"
							class="text-primary hover:underline text-left"
							data-testid="evolve-create-solver"
							onclick={() => { ui.sidebarTab = "library"; ui.evolveDialogOpen = false; }}
						>Create one in Library →</button>
					{/if}
				</label>
				<label class="grid gap-1">
					<span class="text-muted-foreground">iteration budget</span>
					<Input
						type="number"
						min="1"
						max="100"
						bind:value={iterationBudget}
						disabled={submitting}
						data-testid="evolve-iter-budget"
					/>
				</label>
				<label class="grid gap-1">
					<span class="text-muted-foreground">cost budget (USD) — required</span>
					<Input
						type="number"
						step="0.001"
						min="0.001"
						placeholder="0.50"
						bind:value={costBudget}
						disabled={submitting}
						data-testid="evolve-cost-budget"
					/>
					<span class="text-muted-foreground text-[10px]">
						No default. Loop terminates when cumulative spend hits this
						value. The TopBar STOP-ALL button is reachable at any time
						if you change your mind.
					</span>
				</label>
				<label class="grid gap-1">
					<span class="text-muted-foreground">score target (optional, 0–1)</span>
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
				</label>

				{#if error}
					<p class="text-destructive" data-testid="evolve-error">{error}</p>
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
					!orchestratorAgentId ? "Select an orchestrator agent" :
					!solverAgentId ? "Select a solver agent" :
					parsedCost === null ? "Enter a valid cost budget (> 0)" : ""}
				data-testid="evolve-submit"
			>{submitting ? "Starting…" : "Start loop"}</Button>
		</Dialog.Footer>
	</Dialog.Content>
</Dialog.Root>
