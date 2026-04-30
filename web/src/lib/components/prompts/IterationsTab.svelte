<script lang="ts">
	// Fourth tab in VersionDetail. Lists every iteration of every loop
	// that targeted the focused prompt — orchestrator run, solver run,
	// score, costs, diff button. Read-only: no launch action lives here
	// (use the "+ Evolve" row action on a version instead).
	import { evolutionStore } from "$lib/assets/EvolutionStore";
	import { agentStore } from "$lib/assets/AgentStore";
	import { ui } from "$lib/stores/ui.svelte";
	import type { EvolutionLoop, RecentRun } from "$lib/api";
	import { humanizeApiError } from "$lib/api";
	import { timeago } from "$lib/format";
	import { logErr } from "$lib/debug";

	interface Props {
		promptId: string | null;
		recentRuns: RecentRun[];
	}
	let { promptId, recentRuns }: Props = $props();

	let loops = $state<EvolutionLoop[]>([]);
	let loadingError = $state<string | null>(null);
	// True when the focused prompt is a coach (i.e. linked from at
	// least one orchestrator agent). Drives the empty-state copy and
	// the loops filter — for a coach we look up loops by orchestrator
	// agent linkage, not by `target_prompt_id`. Pre-fix the tab said
	// "No loops have run on this prompt yet" for every coach because
	// no loop has its coach as the target.
	let isCoach = $state(false);

	$effect(() => {
		const ws = ui.selectedWorkspaceId;
		const pid = promptId;
		const reload = ui.reloadVersion;
		// Re-run when an active loop on this prompt updates so the
		// table reflects the new iteration without a manual refresh.
		// Read .size as the reactive signal — `void ui.activeLoops`
		// has no documented dependency-tracking contract in Svelte 5
		// and could be pruned by a future compiler optimization.
		const _activeLoopSize = ui.activeLoops.size;
		void reload;
		void _activeLoopSize;
		if (!ws || !pid) {
			loops = [];
			isCoach = false;
			return;
		}
		let cancelled = false;
		loadingError = null;
		// Fetch agents and loops in parallel, then join. For a target
		// prompt the `agents` join is a no-op; for a coach prompt it
		// resolves which orchestrator agents link here, then which
		// loops are powered by those agents.
		Promise.all([evolutionStore.list(ws), agentStore.list({ workspace: ws })])
			.then(([all, agents]) => {
				if (cancelled) return;
				const orchAgentIdsForCoach = new Set(
					agents
						.filter((a) => a.kind === "orchestrator" && a.prompt_id === pid)
						.map((a) => a.id),
				);
				isCoach = orchAgentIdsForCoach.size > 0;
				loops = all
					.filter((lp) =>
						isCoach
							? orchAgentIdsForCoach.has(lp.orchestrator_agent_id)
							: lp.target_prompt_id === pid,
					)
					.sort((a, b) => b.started_ns - a.started_ns);
			})
			.catch((e) => {
				if (!cancelled) {
					loadingError = humanizeApiError(e);
					logErr("IterationsTab.load", "failed", e);
				}
			});
		return () => {
			cancelled = true;
		};
	});

	function jumpToRun(workspace: string, run_id: string | null) {
		if (!run_id) return;
		// Look up session from recent runs; fall back to letting the
		// inspector self-heal via /api/runs/active.
		const r = recentRuns.find((x) => x.run_id === run_id);
		if (r) {
			ui.focused = {
				kind: "run",
				id: run_id,
				session_id: r.session_id,
				workspace: r.workspace,
			};
		} else {
			ui.focused = { kind: "run", id: run_id, workspace };
		}
		ui.viewMode = "timeline";
	}

	function compareVersion(versionId: string) {
		// Use the existing compareBaseId machinery. The diff renders
		// against the currently-active version pin.
		ui.compareBaseId = versionId;
		ui.vdTab = "diff";
	}

	function fmtCost(v: number | null): string {
		// Zero-dollar costs read as data but carry none — mute them so
		// the eye stops parsing trailing zeros. Sub-cent costs round up
		// to a `<$0.01` marker that still says "this cost something."
		if (v === null || v === undefined) return "—";
		if (v === 0) return "—";
		if (v < 0.01) return "<$0.01";
		return `$${v.toFixed(2)}`;
	}
	function fmtScore(v: number | null): string {
		if (v === null || v === undefined) return "—";
		// Two decimals is the resolution scoring actually has; the
		// trailing 0 in 1.000 is visual weight without information.
		return v.toFixed(2);
	}
	function fmtLoopCost(used: number, budget: number): string {
		// Don't render `$0.00 / $0.50` for a loop that never ran — the
		// "spent zero of half a dollar" framing is noise, not signal.
		if (used === 0 && budget > 0) return `budget $${budget.toFixed(2)}`;
		if (used === 0) return "";
		return `$${used.toFixed(2)} / $${budget.toFixed(2)}`;
	}
</script>

<div class="it" data-testid="iterations-tab">
	{#if loadingError}
		<p class="empty err">{loadingError}</p>
	{:else if !promptId}
		<p class="empty">Pick a prompt to see iterations.</p>
	{:else if loops.length === 0}
		<p class="empty">
			{#if isCoach}
				No loops have used this coach yet.
			{:else}
				No loops have run on this prompt yet.
			{/if}
		</p>
	{:else}
		{#each loops as lp (lp.id)}
			{@const costStr = fmtLoopCost(lp.cost_used_usd, lp.cost_budget_usd)}
			<div class="loop-block" data-testid="iterations-loop-{lp.id}">
				<header>
					<span class="loop-id">loop …{lp.id.slice(-8)}</span>
					<span class="loop-status" data-status={lp.status}>{lp.status.replace(/_/g, " ")}</span>
					{#if costStr}<span class="loop-cost">{costStr}</span>{/if}
					{#if lp.iterations.length > 0}
						<span class="loop-iters">{lp.iterations.length} iter</span>
					{/if}
					<span class="loop-time">{timeago(lp.started_ns)}</span>
				</header>
				{#if lp.iterations.length === 0}
					<!-- Empty loops carry the same column header as populated
					     ones below, which reads as "data is missing" instead
					     of "this loop never ran." A single muted line is the
					     truth. -->
					<p class="empty-loop-row">no iterations</p>
				{:else}
					<table class="iters">
						<thead>
							<tr>
								<th>#</th>
								<th>score</th>
								<th>solved</th>
								<th>orch</th>
								<th>solver</th>
								<th>cost (orch / solver)</th>
								<th></th>
							</tr>
						</thead>
						<tbody>
							{#each lp.iterations as it (`${lp.id}:${it.index}`)}
								<tr>
									<td>{it.index}</td>
									<td>{fmtScore(it.score)}</td>
									<td>{it.is_solved === null ? "—" : it.is_solved ? "yes" : "no"}</td>
									<td>
										{#if it.orchestrator_run_id}
											<button
												type="button"
												class="link"
												onclick={() => jumpToRun(lp.workspace, it.orchestrator_run_id)}
											>…{it.orchestrator_run_id.slice(-8)}</button>
										{:else}
											—
										{/if}
									</td>
									<td>
										{#if it.run_id}
											<button
												type="button"
												class="link"
												onclick={() => jumpToRun(lp.workspace, it.run_id)}
											>…{it.run_id.slice(-8)}</button>
										{:else}
											—
										{/if}
									</td>
									<td>
										{#if (it.orchestrator_cost_usd ?? 0) === 0 && (it.cost_usd ?? 0) === 0}
											—
										{:else}
											{fmtCost(it.orchestrator_cost_usd)} / {fmtCost(it.cost_usd)}
										{/if}
									</td>
									<td>
										{#if it.version_id}
											<button
												type="button"
												class="link"
												onclick={() => compareVersion(it.version_id)}
												title="Diff this iteration's version against the active version"
											>diff</button>
										{/if}
									</td>
								</tr>
							{/each}
						</tbody>
					</table>
				{/if}
			</div>
		{/each}
	{/if}
</div>

<style>
	.it {
		flex: 1 1 auto;
		min-height: 0;
		overflow: auto;
		padding: 8px 12px;
		font-family: "JetBrains Mono", ui-monospace, monospace;
		font-size: 11px;
		color: var(--text-primary);
	}
	.empty {
		color: var(--text-muted);
		padding: 8px 0;
	}
	.empty.err { color: var(--status-error); }
	.loop-block + .loop-block { margin-top: 16px; }
	header {
		display: flex;
		align-items: baseline;
		gap: 12px;
		font-size: 10px;
		text-transform: lowercase;
		letter-spacing: 0.02em;
		padding: 4px 0;
		border-bottom: 1px solid var(--border-soft);
	}
	.loop-id { color: var(--text-secondary); }
	.loop-status {
		text-transform: uppercase;
		letter-spacing: 0.04em;
		padding: 1px 6px;
		border-radius: 3px;
		border: 1px solid var(--border-soft);
		color: var(--text-muted);
	}
	.loop-status[data-status="done"] { color: var(--status-ok); border-color: var(--status-ok); }
	.loop-status[data-status="failed"] { color: var(--status-error); border-color: var(--status-error); }
	.loop-status[data-status="cancelled"] { color: var(--status-cancel); border-color: var(--status-cancel); }
	.loop-status[data-status="budget_exhausted"] { color: var(--status-warn); border-color: var(--status-warn); }
	.loop-status[data-status="running"] { color: var(--accent); border-color: var(--accent); }
	/* loop-status pushes everything after it to the right, so any
	   subset of {cost, iters, time} stays right-clustered without each
	   sibling having to know which others are present. */
	.loop-status { margin-right: auto; }
	.loop-cost { color: var(--text-secondary); }
	.loop-iters { color: var(--text-muted); }
	.loop-time { color: var(--text-muted); }
	.empty-loop-row {
		margin: 6px 0 0;
		padding: 0 0 0 2px;
		color: var(--text-muted);
		font-size: 10.5px;
		font-style: italic;
	}

	.iters {
		width: 100%;
		border-collapse: collapse;
		margin-top: 4px;
	}
	.iters th, .iters td {
		text-align: left;
		padding: 3px 8px;
		font-size: 11px;
		font-variant-numeric: tabular-nums slashed-zero;
	}
	.iters th {
		font-weight: 500;
		color: var(--text-muted);
		font-size: 9.5px;
		text-transform: uppercase;
		letter-spacing: 0.04em;
	}
	.iters tbody tr:hover { background: var(--surface-2); }
	.link {
		background: transparent;
		border: 0;
		color: var(--text-secondary);
		font: inherit;
		cursor: pointer;
		text-decoration: underline;
		text-underline-offset: 2px;
	}
	.link:hover { color: var(--text-primary); }
</style>
