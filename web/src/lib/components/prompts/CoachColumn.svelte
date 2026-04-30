<script lang="ts">
	// CoachColumn — a *reference* to the coaches that have run on this
	// target prompt. Not a workshop.
	//
	// The coach's actual content (its prompt body, its versions, its
	// linked agents) lives on the coach tab. The orchestrator's
	// per-iteration outputs (thoughts, scores, costs) live on the
	// Iterations tab in col-4. This column owes the user one thing:
	// "which coach was used here, and click to go look at it."
	//
	// Empty state still hosts the "+ start coaching" CTA so the user
	// can hire an orchestrator without leaving the column.

	import type { EvolutionLoop, Prompt } from "$lib/api";
	import { evolutionStore } from "$lib/assets/EvolutionStore";
	import { agentStore } from "$lib/assets/AgentStore";
	import { ui } from "$lib/stores/ui.svelte";
	import { logErr } from "$lib/debug";
	import PaneHeader from "./PaneHeader.svelte";
	import { SubHeaderBar } from "$lib/components/ui/sub-header-bar";
	import { Pill } from "$lib/components/ui/pill";

	interface Props {
		prompt: Prompt | null;
	}
	let { prompt }: Props = $props();

	let loops = $state<EvolutionLoop[]>([]);
	// agent_id → resolved metadata. We keep prompt_id here so a click
	// on a coach reference can navigate straight to the coach tab and
	// pin the right coach prompt — without a second fetch round-trip.
	type AgentRef = { name: string; model: string | null; promptId: string | null };
	let agentsById = $state<Map<string, AgentRef>>(new Map());
	let loadError = $state<string | null>(null);

	$effect(() => {
		const ws = ui.selectedWorkspaceId;
		const pid = prompt?.id ?? null;
		void ui.reloadVersion;
		void ui.activeLoops.size;
		if (!ws || !pid) {
			loops = [];
			agentsById = new Map();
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
						if (a.status === "running" && b.status !== "running") return -1;
						if (b.status === "running" && a.status !== "running") return 1;
						return (b.stopped_ns ?? b.started_ns) - (a.stopped_ns ?? a.started_ns);
					});
				loops = matching;
				const ids = new Set<string>();
				for (const lp of matching) ids.add(lp.orchestrator_agent_id);
				const next = new Map(agentsById);
				await Promise.all(
					Array.from(ids).map(async (id) => {
						if (next.has(id)) return;
						try {
							const a = await agentStore.get(id, { workspace: ws });
							next.set(id, { name: a.name, model: a.model, promptId: a.prompt_id });
						} catch {
							next.set(id, { name: id.slice(0, 8), model: null, promptId: null });
						}
					}),
				);
				if (!cancelled) agentsById = next;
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

	// Group loops by their orchestrator agent so the column shows one
	// row per coach (not per loop). The same coach used in three loops
	// is one row with `3 loops · N iter total`.
	type CoachRef = {
		agentId: string;
		ref: AgentRef;
		loops: EvolutionLoop[];
		running: boolean;
		iterTotal: number;
	};
	const coachRefs = $derived.by<CoachRef[]>(() => {
		const groups = new Map<string, CoachRef>();
		for (const lp of loops) {
			const key = lp.orchestrator_agent_id;
			const ref = agentsById.get(key) ?? { name: key.slice(0, 8), model: null, promptId: null };
			let g = groups.get(key);
			if (!g) {
				g = { agentId: key, ref, loops: [], running: false, iterTotal: 0 };
				groups.set(key, g);
			}
			g.loops.push(lp);
			if (lp.status === "running") g.running = true;
			g.iterTotal += lp.iterations.length;
		}
		// Running coaches sort first; otherwise by most recent activity.
		return Array.from(groups.values()).sort((a, b) => {
			if (a.running !== b.running) return a.running ? -1 : 1;
			const at = Math.max(...a.loops.map((lp) => lp.stopped_ns ?? lp.started_ns));
			const bt = Math.max(...b.loops.map((lp) => lp.stopped_ns ?? lp.started_ns));
			return bt - at;
		});
	});

	const anyRunning = $derived(coachRefs.some((c) => c.running));

	function hireOrchestrator() {
		if (!prompt) return;
		const ws = ui.selectedWorkspaceId;
		if (!ws) return;
		ui.evolvePrefill = { workspace: ws, prompt_id: prompt.id, prompt_name: prompt.name };
		ui.evolveDialogOpen = true;
	}

	function openCoach(c: CoachRef) {
		// Navigate to the coach tab and pin the coach prompt this
		// orchestrator uses. If the agent has no prompt_id, the
		// reference is unresolvable — fall back to switching the tab
		// so the user lands somewhere predictable rather than nowhere.
		ui.promptsHubTab = "coach";
		if (c.ref.promptId) {
			ui.activePromptId = c.ref.promptId;
			ui.focused = { kind: "prompt", id: c.ref.promptId };
		}
	}
</script>

<div class="cc" data-testid="coach-column">
	<PaneHeader
		crumbs={[prompt
			? coachRefs.length === 0
				? "no coach"
				: anyRunning
					? `${coachRefs.length} coach${coachRefs.length === 1 ? "" : "es"} · live`
					: `${coachRefs.length} coach${coachRefs.length === 1 ? "" : "es"}`
			: "coach"]}
		actionLabel={prompt && !anyRunning ? "+ coach" : undefined}
		onAction={prompt && !anyRunning ? hireOrchestrator : undefined}
		testid="coach-header"
		actionTestid="coach-hire"
	/>
	<SubHeaderBar testid="coach-subheader" />

	<div class="cc-body" data-testid="coach-body">
		{#if loadError}
			<p class="empty err">{loadError}</p>
		{:else if !prompt}
			<p class="empty">Pick a prompt to see its coach.</p>
		{:else if coachRefs.length === 0}
			<!-- Empty state: a typographic gesture + a CTA. Same shape as
			     before; the column resists filling the space with
			     placeholder cards. -->
			<div class="empty-state">
				<span class="quote-glyph" aria-hidden="true">"</span>
				<p class="empty-line">no coach for this prompt yet</p>
				<button
					type="button"
					class="hire-cta"
					onclick={hireOrchestrator}
					data-testid="coach-empty-hire"
				>+ start coaching</button>
				<p class="empty-hint">
					A coach agent reads each run's results and rewrites the prompt,
					iteration by iteration, until the score hits your target — or your
					budget runs out.
				</p>
			</div>
		{:else}
			<!-- One row per unique coach. Same canonical row vocabulary
			     and 5-column shape as col-1 / col-2 (.dash-list-* in
			     app.css). The trailing `time` column hosts the
			     navigation cue (a muted → glyph; "live" replaces it
			     when a loop is in flight). Keeping the column count
			     identical across the three lists is what stops the
			     row from overflowing its container at narrow widths. -->
			<ul class="dash-list" data-testid="coach-ref-list">
				{#each coachRefs as c (c.agentId)}
					<li
						class="dash-list-row"
						class:is-active={c.running}
						class:is-unresolved={!c.ref.promptId}
						data-testid="coach-ref-row"
						data-agent-id={c.agentId}
					>
						<button
							type="button"
							class="dash-list-row-body"
							onclick={() => openCoach(c)}
							disabled={!c.ref.promptId}
							title={c.ref.promptId
								? "Open this coach in the coach tab"
								: "This coach prompt is no longer available"}
						>
							<span class="dash-list-rail" aria-hidden="true"></span>
							<span class="dash-list-line-1">
								<span class="dash-list-identity">@{c.ref.name}</span>
								{#if c.ref.model}<Pill label={c.ref.model} />{/if}
							</span>
							<span class="dash-list-line-2">
								<span class="dash-list-cell">
									{c.loops.length} loop{c.loops.length === 1 ? "" : "s"}
								</span>
								{#if c.iterTotal > 0}
									<span class="dash-list-cell tone-secondary">{c.iterTotal} iter</span>
								{:else}
									<span class="dash-list-cell">—</span>
								{/if}
								<span class="dash-list-time ref-time">
									{#if c.running}
										<span class="ref-live">live</span>
									{:else}
										<span class="ref-arrow" aria-hidden="true">→</span>
									{/if}
								</span>
							</span>
						</button>
					</li>
				{/each}
			</ul>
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
	/* Padding stays at zero so the populated `.dash-list` inside lines
	   up baseline-for-baseline with col-1 / col-2 (those columns also
	   place .dash-list flush against their subheader strip). The empty
	   state owns its own 32px padding via .empty-state below.
	   `overflow: hidden` (not auto) so the inner .dash-list owns the
	   single scroll context — matching .pl / .vl in the sibling columns.
	   Two nested overflow-auto containers tripped the audit's "≤1
	   scroll context" rule at narrow viewports. */
	.cc-body {
		flex: 1 1 auto;
		min-height: 0;
		overflow: hidden;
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

	/* ── Reference list ──────────────────────────────────────────────── */

	/* Disabled row (unresolved coach prompt) — dim instead of
	   disallowing hover entirely so the affordance still reads. */
	.dash-list-row.is-unresolved { opacity: 0.55; }
	.dash-list-row.is-unresolved .dash-list-row-body { cursor: not-allowed; }
	.dash-list-row.is-unresolved:hover { background: transparent; }

	/* The time slot here carries a navigation cue rather than a
	   timestamp: "live" pulses for a running loop, otherwise a muted →
	   that brightens on hover to read as "click to navigate." Lives
	   inside dash-list-time so the right-edge alignment matches col-1
	   / col-2 timestamps exactly. */
	.ref-time {
		display: inline-flex;
		align-items: center;
		justify-content: flex-end;
	}
	.ref-arrow {
		font-family: var(--font-mono);
		font-size: 12px;
		color: var(--text-muted);
		transition: color 120ms ease-out;
	}
	.dash-list-row:hover .ref-arrow { color: var(--accent); }
	.dash-list-row.is-unresolved:hover .ref-arrow { color: var(--text-muted); }
	.ref-live {
		font-size: 9px;
		text-transform: uppercase;
		letter-spacing: 0.08em;
		color: var(--accent);
		padding: 1px 5px;
		border: 1px solid var(--accent);
		border-radius: 2px;
	}

	/* Matches the VersionList "Pick a prompt to see versions." treatment
	   so the two sibling columns share an empty-state baseline. */
	.empty {
		padding: 24px 12px;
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
