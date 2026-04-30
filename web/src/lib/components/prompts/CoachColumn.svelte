<script lang="ts">
	// CoachColumn — the orchestrator's *voice* on this prompt.
	//
	// Most surfaces in this app treat the orchestrator as a config field:
	// a dropdown in the EvolveDialog, a `loop · orch` Pill on a run row.
	// This column treats it as an actor. Each iteration is a "thought"
	// the coach has spoken — its model_response text, not its diff —
	// followed by what the coach decided to do (write a new version) and
	// how that turned out (score, cost). Read top-down it's a thread of
	// reasoning, not a table of numbers.
	//
	// Empty state is intentionally quiet: a single quote glyph and a
	// "+ hire orchestrator" CTA. Three columns of dense data already
	// surround this; the coach panel earns its width by being legible,
	// not by being busy.

	import type { EvolutionLoop, Prompt, RunEvent } from "$lib/api";
	import { evolutionStore } from "$lib/assets/EvolutionStore";
	import { agentStore } from "$lib/assets/AgentStore";
	import { runStore } from "$lib/assets/RunStore";
	import { ui } from "$lib/stores/ui.svelte";
	import { timeago } from "$lib/format";
	import { logErr } from "$lib/debug";
	import PaneHeader from "./PaneHeader.svelte";
	import { SubHeaderBar } from "$lib/components/ui/sub-header-bar";

	interface Props {
		prompt: Prompt | null;
	}
	let { prompt }: Props = $props();

	// Loops on this prompt, sorted: running first, then completed by
	// stopped_ns desc.
	let loops = $state<EvolutionLoop[]>([]);
	// agent_id → { name, model } for orchestrators we render.
	let agentsById = $state<Map<string, { name: string; model: string | null }>>(
		new Map(),
	);
	// orchestrator_run_id → first model_response text. Lazy fetch per
	// iteration; we batch on column load and merge as results land.
	let thoughtsByRunId = $state<Map<string, string>>(new Map());
	let loadError = $state<string | null>(null);

	const activeLoop = $derived(loops.find((lp) => lp.status === "running") ?? null);
	const pastLoops = $derived(loops.filter((lp) => lp.status !== "running"));

	$effect(() => {
		const ws = ui.selectedWorkspaceId;
		const pid = prompt?.id ?? null;
		void ui.reloadVersion;
		void ui.activeLoops.size;
		if (!ws || !pid) {
			loops = [];
			agentsById = new Map();
			thoughtsByRunId = new Map();
			return;
		}
		let cancelled = false;
		loadError = null;
		(async () => {
			try {
				const all = await evolutionStore.list(ws);
				if (cancelled) return;
				const matching = all
					.filter((lp) => lp.target_prompt_id === pid)
					.sort((a, b) => {
						// running first, then by stopped_ns desc
						if (a.status === "running" && b.status !== "running") return -1;
						if (b.status === "running" && a.status !== "running") return 1;
						return (b.stopped_ns ?? b.started_ns) - (a.stopped_ns ?? a.started_ns);
					});
				loops = matching;
				// Resolve orchestrator agents for the speaker line.
				const ids = new Set<string>();
				for (const lp of matching) ids.add(lp.orchestrator_agent_id);
				const next = new Map(agentsById);
				await Promise.all(
					Array.from(ids).map(async (id) => {
						if (next.has(id)) return;
						try {
							const a = await agentStore.get(id, { workspace: ws });
							next.set(id, { name: a.name, model: a.model });
						} catch {
							next.set(id, { name: id.slice(0, 8), model: null });
						}
					}),
				);
				if (!cancelled) agentsById = next;

				// Fetch orchestrator-run events for the active loop's
				// iterations. Past loops keep their thoughts loaded only
				// when the user expands them (deferred — see toggleLoop).
				if (matching.length > 0 && matching[0].status === "running") {
					await fetchThoughtsForLoop(matching[0]);
				}
			} catch (e) {
				if (cancelled) return;
				loadError = (e as Error).message;
				logErr("CoachColumn.load", "failed", e);
			}
		})();
		return () => {
			cancelled = true;
		};
	});

	async function fetchThoughtsForLoop(lp: EvolutionLoop) {
		if (!lp.session_id) return;
		const ws = lp.workspace;
		const sid = lp.session_id;
		const next = new Map(thoughtsByRunId);
		await Promise.all(
			lp.iterations.map(async (it) => {
				const rid = it.orchestrator_run_id;
				if (!rid) return;
				if (next.has(rid)) return;
				try {
					const detail = await runStore.get(rid, { workspace: ws, session: sid });
					const text = extractThought(detail.events);
					next.set(rid, text);
				} catch {
					next.set(rid, "");
				}
			}),
		);
		thoughtsByRunId = next;
	}

	function extractThought(events: RunEvent[]): string {
		// First model_response on the run holds the orchestrator's
		// reasoning + the proposed prompt body. Its `text` field is the
		// raw LLM output — we render it verbatim, no parsing.
		for (const e of events) {
			if (e.kind === "model_response" && typeof e.text === "string") {
				return e.text;
			}
		}
		return "";
	}

	function speakerOf(agentId: string): { name: string; model: string | null } {
		return agentsById.get(agentId) ?? { name: agentId.slice(0, 8), model: null };
	}

	function versionLabel(versionId: string | null): string | null {
		if (!versionId || !prompt) return null;
		const v = prompt.versions.find((x) => x.id === versionId);
		return v ? `v${v.version}` : null;
	}

	function deltaTo(loop: EvolutionLoop, idx: number): number | null {
		// Score delta vs previous iteration. Null if either side is
		// missing — we leave the field blank rather than print "+0".
		const cur = loop.iterations[idx];
		if (!cur || cur.score === null || cur.score === undefined) return null;
		const prev = loop.iterations[idx - 1];
		if (!prev || prev.score === null || prev.score === undefined) return null;
		return cur.score - prev.score;
	}

	function fmtDelta(d: number | null): string {
		if (d === null) return "";
		const sign = d > 0 ? "+" : d < 0 ? "−" : "±";
		return `${sign}${Math.abs(d).toFixed(2)}`;
	}

	function jumpToOrchRun(workspace: string, session_id: string, run_id: string | null) {
		if (!run_id) return;
		ui.focused = { kind: "run", id: run_id, session_id, workspace };
	}

	function hireOrchestrator() {
		if (!prompt) return;
		const ws = ui.selectedWorkspaceId;
		if (!ws) return;
		ui.evolvePrefill = { workspace: ws, prompt_id: prompt.id, prompt_name: prompt.name };
		ui.evolveDialogOpen = true;
	}

	let expandedLoopIds = $state<Set<string>>(new Set());
	function toggleLoop(lp: EvolutionLoop) {
		const next = new Set(expandedLoopIds);
		if (next.has(lp.id)) next.delete(lp.id);
		else {
			next.add(lp.id);
			void fetchThoughtsForLoop(lp);
		}
		expandedLoopIds = next;
	}
</script>

<div class="cc" data-testid="coach-column">
	<PaneHeader
		crumbs={prompt
			? activeLoop
				? [prompt.name, "1 coach"]
				: pastLoops.length > 0
					? [prompt.name, `${pastLoops.length} past`]
					: [prompt.name, "no coach"]
			: ["no prompt"]}
		actionLabel={prompt && !activeLoop ? "+ hire" : undefined}
		onAction={prompt && !activeLoop ? hireOrchestrator : undefined}
		testid="coach-header"
		actionTestid="coach-hire"
	/>
	<SubHeaderBar testid="coach-subheader" />

	<div class="cc-body" data-testid="coach-body">
		{#if loadError}
			<p class="empty err">{loadError}</p>
		{:else if !prompt}
			<p class="empty">Pick a prompt to see its coach.</p>
		{:else if loops.length === 0}
			<!-- Empty state: a single typographic gesture, then a CTA.
			     Resists the urge to fill the panel with placeholder
			     boxes / illustrative text. -->
			<div class="empty-state">
				<span class="quote-glyph" aria-hidden="true">"</span>
				<p class="empty-line">no coach for this prompt yet</p>
				<button
					type="button"
					class="hire-cta"
					onclick={hireOrchestrator}
					data-testid="coach-empty-hire"
				>+ hire orchestrator</button>
				<p class="empty-hint">
					An orchestrator agent reads the prompt's results and rewrites it,
					iteration by iteration, until the score crosses a target — or your
					budget runs out.
				</p>
			</div>
		{:else}
			<!-- Conversation thread. Newest iteration of the active loop
			     is at the top so the live "thought" is always above the
			     fold; past loops collapse into a single line each, with
			     their own threads on demand. -->
			{#if activeLoop}
				{@const speaker = speakerOf(activeLoop.orchestrator_agent_id)}
				{@const orderedIters = [...activeLoop.iterations].sort((a, b) => b.index - a.index)}
				<div class="thread" data-loop-id={activeLoop.id} data-status="running">
					<div class="speaker">
						<span class="dot" aria-hidden="true"></span>
						<span class="name">@{speaker.name}</span>
						{#if speaker.model}<span class="model">· {speaker.model}</span>{/if}
						<span class="meta">
							iter {activeLoop.iterations.length}/{activeLoop.iteration_budget}
							· ${activeLoop.cost_used_usd.toFixed(4)} / ${activeLoop.cost_budget_usd.toFixed(4)}
						</span>
					</div>

					{#each orderedIters as it (it.index)}
						{@const thought = it.orchestrator_run_id
							? thoughtsByRunId.get(it.orchestrator_run_id) ?? ""
							: ""}
						{@const verLabel = versionLabel(it.version_id)}
						{@const isLatest = it.index === activeLoop.iterations.length - 1}
						<article
							class="card"
							class:latest={isLatest}
							data-testid="coach-card"
							data-iter={it.index}
						>
							<header class="card-head">
								<span class="card-iter">iter {it.index}</span>
								{#if it.started_ns}
									<span class="card-time">{timeago(it.started_ns)}</span>
								{/if}
								{#if isLatest && activeLoop.status === "running"}
									<span class="live-pulse" aria-label="live">live</span>
								{/if}
							</header>
							{#if thought}
								<blockquote class="thought">{thought}</blockquote>
							{:else if isLatest && activeLoop.status === "running"}
								<p class="thought-pending">…thinking</p>
							{:else}
								<p class="thought-empty">(no reasoning recorded)</p>
							{/if}
							<footer class="card-foot">
								{#if verLabel}
									<button
										type="button"
										class="foot-link"
										onclick={() => (ui.activePromptVersionId = it.version_id)}
										title="View this version"
									>→ {verLabel}</button>
								{/if}
								{#if it.score !== null && it.score !== undefined}
									<span class="foot-score">
										score {it.score.toFixed(2)}
										{#if deltaTo(activeLoop, it.index) !== null}
											<span class="foot-delta" data-tone={(deltaTo(activeLoop, it.index) ?? 0) > 0 ? "up" : (deltaTo(activeLoop, it.index) ?? 0) < 0 ? "down" : "flat"}>
												{fmtDelta(deltaTo(activeLoop, it.index))}
											</span>
										{/if}
									</span>
								{/if}
								{#if it.cost_usd !== null && it.cost_usd !== undefined}
									<span class="foot-cost">${(it.cost_usd + (it.orchestrator_cost_usd ?? 0)).toFixed(4)}</span>
								{/if}
								{#if it.orchestrator_run_id}
									<button
										type="button"
										class="foot-link end"
										onclick={() =>
											activeLoop &&
											jumpToOrchRun(
												activeLoop.workspace,
												activeLoop.session_id,
												it.orchestrator_run_id,
											)}
										title="Open this orchestrator run in the inspector"
									>open</button>
								{/if}
							</footer>
						</article>
					{/each}
				</div>
			{/if}

			{#if pastLoops.length > 0}
				<div class="past-section">
					<div class="past-label">past coaches</div>
					{#each pastLoops as lp (lp.id)}
						{@const sp = speakerOf(lp.orchestrator_agent_id)}
						{@const expanded = expandedLoopIds.has(lp.id)}
						<div class="past-loop" data-status={lp.status} data-expanded={expanded}>
							<button
								type="button"
								class="past-summary"
								onclick={() => toggleLoop(lp)}
								data-testid="coach-past-summary"
							>
								<span class="caret" aria-hidden="true">{expanded ? "▾" : "▸"}</span>
								<span class="past-name">@{sp.name}</span>
								{#if sp.model}<span class="past-model">· {sp.model}</span>{/if}
								<span class="past-meta">
									{lp.iterations.length} iter · ${lp.cost_used_usd.toFixed(4)} ·
									<span class="past-status">{lp.status.replace(/_/g, " ")}</span>
								</span>
								<span class="past-time">{timeago(lp.stopped_ns ?? lp.started_ns)}</span>
							</button>
							{#if expanded}
								{@const orderedIters = [...lp.iterations].sort((a, b) => b.index - a.index)}
								<div class="past-thread">
									{#if orderedIters.length === 0}
										<!-- Loop terminated before completing any
										     iteration — typical when the orchestrator
										     LLM call failed (e.g. missing OPENAI_API_KEY)
										     or the user cancelled immediately. Show
										     the failure / stop reason so the user knows
										     why nothing happened. -->
										<article class="card past empty-loop">
											<header class="card-head">
												<span class="card-iter">no iterations completed</span>
												{#if lp.stopped_ns}
													<span class="card-time">{timeago(lp.stopped_ns)}</span>
												{/if}
											</header>
											<dl class="empty-facts">
												<dt>status</dt><dd>{lp.status.replace(/_/g, " ")}</dd>
												{#if lp.stop_reason}
													<dt>stop reason</dt><dd>{lp.stop_reason.replace(/_/g, " ")}</dd>
												{/if}
												{#if lp.failure_reason}
													<dt>failure</dt><dd class="failure">{lp.failure_reason}</dd>
												{/if}
												<dt>iteration budget</dt><dd>{lp.iteration_budget}</dd>
												<dt>cost cap</dt><dd>${lp.cost_budget_usd.toFixed(4)}</dd>
											</dl>
											<footer class="card-foot">
												<span class="empty-hint">
													{lp.consecutive_failures > 0
														? `${lp.consecutive_failures} consecutive orchestrator failure${lp.consecutive_failures === 1 ? "" : "s"} before termination`
														: "no orchestrator calls were made"}
												</span>
											</footer>
										</article>
									{/if}
									{#each orderedIters as it (it.index)}
										{@const thought = it.orchestrator_run_id
											? thoughtsByRunId.get(it.orchestrator_run_id) ?? ""
											: ""}
										{@const verLabel = versionLabel(it.version_id)}
										<article class="card past">
											<header class="card-head">
												<span class="card-iter">iter {it.index}</span>
												{#if it.started_ns}
													<span class="card-time">{timeago(it.started_ns)}</span>
												{/if}
											</header>
											{#if thought}
												<blockquote class="thought">{thought}</blockquote>
											{/if}
											<footer class="card-foot">
												{#if verLabel}
													<button
														type="button"
														class="foot-link"
														onclick={() => (ui.activePromptVersionId = it.version_id)}
													>→ {verLabel}</button>
												{/if}
												{#if it.score !== null && it.score !== undefined}
													<span class="foot-score">score {it.score.toFixed(2)}</span>
												{/if}
												{#if it.orchestrator_run_id}
													<button
														type="button"
														class="foot-link end"
														onclick={() => jumpToOrchRun(lp.workspace, lp.session_id, it.orchestrator_run_id)}
													>open</button>
												{/if}
											</footer>
										</article>
									{/each}
								</div>
							{/if}
						</div>
					{/each}
				</div>
			{/if}
		{/if}
	</div>
</div>

<style>
	.cc {
		flex: 1 1 auto;
		min-height: 0;
		display: flex;
		flex-direction: column;
		overflow: hidden;
		background: var(--surface-1);
	}
	.cc-body {
		flex: 1 1 auto;
		min-height: 0;
		overflow-y: auto;
		padding: 12px 12px 24px;
	}

	/* ── Empty state ─────────────────────────────────────────────────── */

	.empty-state {
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: 12px;
		padding: 32px 16px;
		text-align: center;
	}
	.quote-glyph {
		font-family: Georgia, "Times New Roman", serif;
		font-size: 72px;
		line-height: 0.6;
		color: var(--accent);
		opacity: 0.45;
		user-select: none;
	}
	.empty-line {
		margin: 0;
		font-family: var(--font-mono);
		font-size: 11px;
		color: var(--text-muted);
		letter-spacing: 0.02em;
		text-transform: lowercase;
	}
	.hire-cta {
		font-family: var(--font-mono);
		font-size: 11px;
		text-transform: lowercase;
		letter-spacing: 0.04em;
		padding: 6px 14px;
		background: transparent;
		border: 1px solid var(--accent);
		border-radius: 4px;
		color: var(--accent);
		cursor: pointer;
		transition: background 80ms ease-out, color 80ms ease-out;
	}
	.hire-cta:hover {
		background: var(--accent);
		color: var(--surface-0);
	}
	.empty-hint {
		max-width: 32ch;
		margin: 8px 0 0;
		font-family: var(--font-sans);
		font-size: 11.5px;
		line-height: 1.55;
		color: var(--text-muted);
	}

	/* ── Active thread ────────────────────────────────────────────────── */

	.thread {
		display: flex;
		flex-direction: column;
		gap: 12px;
	}
	.speaker {
		display: flex;
		align-items: baseline;
		gap: 6px;
		padding: 4px 4px 8px;
		font-family: var(--font-mono);
		font-size: 11px;
		color: var(--text-secondary);
	}
	.speaker .dot {
		width: 6px;
		height: 6px;
		border-radius: 999px;
		background: var(--accent);
		animation: pulse 1.4s ease-in-out infinite;
		display: inline-block;
		align-self: center;
	}
	.speaker .name { color: var(--text-primary); font-weight: 500; }
	.speaker .model { color: var(--text-muted); }
	.speaker .meta {
		margin-left: auto;
		color: var(--text-muted);
		font-size: 10px;
	}

	.card {
		position: relative;
		padding: 8px 10px 8px 14px;
		border-left: 2px solid var(--border-soft);
		background: transparent;
		transition: border-color 120ms ease-out;
	}
	.card.latest {
		border-left-color: var(--accent);
	}
	.card-head {
		display: flex;
		align-items: baseline;
		gap: 8px;
		font-family: var(--font-mono);
		font-size: 10px;
		color: var(--text-muted);
		letter-spacing: 0.04em;
		text-transform: lowercase;
	}
	.card-iter { color: var(--text-secondary); }
	.card-time { margin-left: auto; }
	.live-pulse {
		font-size: 9px;
		text-transform: uppercase;
		letter-spacing: 0.08em;
		color: var(--accent);
		padding: 1px 5px;
		border: 1px solid var(--accent);
		border-radius: 2px;
		animation: pulse 1.4s ease-in-out infinite;
	}

	/* The orchestrator's words. Italic + a slightly warmer gray than
	   surrounding meta text so they read as quoted speech. */
	.thought {
		margin: 6px 0 8px;
		font-family: var(--font-sans);
		font-size: 12px;
		line-height: 1.55;
		color: var(--text-primary);
		font-style: italic;
		white-space: pre-wrap;
		overflow-wrap: anywhere;
	}
	.thought-pending {
		margin: 6px 0 8px;
		font-family: var(--font-mono);
		font-size: 11px;
		color: var(--text-muted);
		font-style: italic;
		opacity: 0.7;
		animation: pulse 1.4s ease-in-out infinite;
	}
	.thought-empty {
		margin: 4px 0 8px;
		font-family: var(--font-mono);
		font-size: 10.5px;
		color: var(--text-muted);
	}

	.card-foot {
		display: flex;
		align-items: center;
		gap: 10px;
		font-family: var(--font-mono);
		font-size: 10px;
		color: var(--text-muted);
		letter-spacing: 0.02em;
	}
	.foot-link {
		background: transparent;
		border: 0;
		color: var(--text-secondary);
		font: inherit;
		padding: 0;
		cursor: pointer;
		text-transform: lowercase;
	}
	.foot-link:hover { color: var(--text-primary); }
	.foot-link.end { margin-left: auto; }
	.foot-score { color: var(--text-secondary); }
	.foot-cost { color: var(--text-muted); }
	.foot-delta[data-tone="up"]   { color: var(--status-ok); }
	.foot-delta[data-tone="down"] { color: var(--status-error); }
	.foot-delta[data-tone="flat"] { color: var(--text-muted); }

	/* ── Past coaches ────────────────────────────────────────────────── */

	.past-section {
		margin-top: 24px;
		display: flex;
		flex-direction: column;
		gap: 4px;
	}
	.past-label {
		font-family: var(--font-mono);
		font-size: 9px;
		letter-spacing: 0.08em;
		text-transform: uppercase;
		color: var(--text-muted);
		padding: 0 4px 4px;
		border-bottom: 1px solid var(--border-soft);
	}
	.past-loop { display: flex; flex-direction: column; }
	.past-summary {
		display: flex;
		align-items: baseline;
		gap: 6px;
		padding: 6px 4px;
		background: transparent;
		border: 0;
		text-align: left;
		font-family: var(--font-mono);
		font-size: 10.5px;
		color: var(--text-secondary);
		cursor: pointer;
	}
	.past-summary:hover { color: var(--text-primary); }
	.caret { color: var(--text-muted); width: 8px; }
	.past-name { color: var(--text-primary); font-weight: 500; }
	.past-model { color: var(--text-muted); }
	.past-meta {
		margin-left: auto;
		font-size: 10px;
		color: var(--text-muted);
	}
	.past-status { color: var(--text-secondary); margin-left: 4px; }
	.past-time { font-size: 10px; color: var(--text-muted); }
	.past-thread {
		display: flex;
		flex-direction: column;
		gap: 8px;
		padding: 4px 0 12px 16px;
	}
	.card.past { border-left-color: var(--border-soft); padding-left: 12px; }

	/* Empty-loop expansion: a past loop that recorded zero iterations
	   (typical for an orchestrator that failed before its first LLM
	   call — missing OPENAI_API_KEY, etc.). Show the loop's terminal
	   metadata so the user knows WHY nothing happened. */
	.card.past.empty-loop { opacity: 0.85; }
	.empty-facts {
		display: grid;
		grid-template-columns: 110px 1fr;
		gap: 4px 10px;
		margin: 4px 0 6px;
		padding: 0;
		font-family: var(--font-mono);
		font-size: 10.5px;
	}
	.empty-facts :global(dt) { color: var(--text-muted); text-transform: lowercase; }
	.empty-facts :global(dd) { margin: 0; color: var(--text-secondary); word-break: break-word; }
	.empty-facts :global(dd.failure) { color: var(--status-error); font-size: 10px; line-height: 1.4; }

	.empty {
		padding: 16px 4px;
		color: var(--text-muted);
		font-family: var(--font-mono);
		font-size: 11px;
	}
	.empty.err { color: var(--status-error); }

	@keyframes pulse {
		0%, 100% { opacity: 0.5; }
		50%      { opacity: 1; }
	}
</style>
