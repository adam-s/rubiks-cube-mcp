// Group a flat, chronological list of runs by `meta.loop_id` so the
// sidebar can render a synthesized loop-header row with all of the
// loop's runs (every orchestrator + every solver across N iterations)
// nested underneath. Pure function so the unit tests don't have to
// render any Svelte component to exercise the algorithm.
//
// Pre-fix (commit 713c8ca): the parent row was one specific
// orchestrator run. A 5-iteration loop has 5 orchestrators and 5
// solvers; `Map.set(loop_id, orch_run)` kept only the last one and
// the other 4 orchestrators silently disappeared from the sidebar.
//
// Now: a `loop` group carries `loop_id` and the full chronological
// `runs[]` (all kinds). The parent UI is synthesized from loop
// metadata, not picked from any single run.

import type { RecentRun } from "$lib/api";

export type RunGroup =
	| { kind: "solo"; run: RecentRun }
	| { kind: "loop"; loop_id: string; runs: RecentRun[] };

function metaOf(r: RecentRun): Record<string, unknown> {
	return (r as unknown as { meta?: Record<string, unknown> }).meta ?? {};
}

function loopIdOf(r: RecentRun): string | null {
	const m = metaOf(r);
	return typeof m.loop_id === "string" ? m.loop_id : null;
}

/**
 * Group runs by `meta.loop_id`, preserving chronological order. The
 * loop's first appearance in `items` determines where the loop group
 * surfaces in the output; solo runs stay in place.
 *
 * Each `loop` group carries the FULL set of runs that share the
 * loop_id — orchestrators AND solvers across every iteration.
 */
export function groupByLoop(items: RecentRun[]): RunGroup[] {
	const byLoop = new Map<string, RecentRun[]>();
	const firstSeen = new Map<string, number>();
	type Positioned = { group: RunGroup; index: number };
	const positioned: Positioned[] = [];

	items.forEach((r, idx) => {
		const loopId = loopIdOf(r);
		if (!loopId) {
			positioned.push({ group: { kind: "solo", run: r }, index: idx });
			return;
		}
		if (!firstSeen.has(loopId)) firstSeen.set(loopId, idx);
		const arr = byLoop.get(loopId);
		if (arr) arr.push(r);
		else byLoop.set(loopId, [r]);
	});

	for (const [loopId, runs] of byLoop) {
		positioned.push({
			group: { kind: "loop", loop_id: loopId, runs },
			index: firstSeen.get(loopId) ?? Number.MAX_SAFE_INTEGER,
		});
	}

	positioned.sort((a, b) => a.index - b.index);
	return positioned.map((p) => p.group);
}

/**
 * Sum tokens / cost across every run in a loop, plus derive the
 * iteration count from the number of orchestrator runs (one per
 * iteration). Used by RunListItem to render the synthesized loop
 * header with the loop's *total* spend rather than any one run's.
 *
 * Note: iterations is approximate when the recent-runs window has
 * truncated older orchestrators — it counts what's visible. The
 * source of truth is the loop record's `iteration` field, which the
 * sidebar can't fetch synchronously per row. Visible-orch-count is
 * close enough for an at-a-glance overview.
 */
export function loopRollup(runs: RecentRun[]): {
	tokensIn: number;
	tokensOut: number;
	cost: number;
	iterations: number;
} {
	let tokensIn = 0;
	let tokensOut = 0;
	let cost = 0;
	let iterations = 0;
	for (const r of runs) {
		const m = metaOf(r);
		if (typeof m.tokens_in === "number") tokensIn += m.tokens_in;
		if (typeof m.tokens_out === "number") tokensOut += m.tokens_out;
		if (typeof m.cost_usd === "number") cost += m.cost_usd;
		if (m.kind === "orchestrator") iterations += 1;
	}
	return { tokensIn, tokensOut, cost, iterations };
}

/**
 * Best-effort derivation of the loop's target prompt id from any
 * run's meta. All runs in a loop reference the same target prompt
 * (orchestrators iterate on it; solvers run it), so any run's
 * `prompt_id` answers. Used to navigate from the loop header to the
 * prompts view.
 */
export function loopTargetPromptId(runs: RecentRun[]): string | null {
	for (const r of runs) {
		const m = metaOf(r);
		if (typeof m.prompt_id === "string") return m.prompt_id;
	}
	return null;
}

/**
 * Best-effort newest-run timestamp for the "age" cell on the loop
 * header. Falls back to the first run's `started_ns`.
 */
export function loopMostRecentNs(runs: RecentRun[]): number | null {
	let max: number | null = null;
	for (const r of runs) {
		const ts = r.started_ns ?? null;
		if (ts !== null && (max === null || ts > max)) max = ts;
	}
	return max;
}
