// Group a flat, chronological list of runs by `meta.loop_id` so the
// sidebar can render orchestrator + solver pairs as one collapsible
// item instead of N scattered siblings. Pure function so the unit
// tests don't have to render any Svelte component to exercise the
// algorithm.
//
// The skill flagged this as the J7 sidebar polish: today an
// orchestrator and its 5 iterations show as 6 unrelated rows. After
// grouping, the user sees one expandable row per loop with the
// rollup totals in the orchestrator's row.

import type { RecentRun } from "$lib/api";

export type RunGroup =
	| { kind: "solo"; run: RecentRun }
	| { kind: "loop"; orchestrator: RecentRun; solvers: RecentRun[] };

interface MetaWithLoop {
	loop_id?: string | null;
	kind?: string | null;
}

function loopMeta(r: RecentRun): MetaWithLoop {
	const m = (r as unknown as { meta?: Record<string, unknown> }).meta ?? {};
	return {
		loop_id: typeof m.loop_id === "string" ? m.loop_id : null,
		kind: typeof m.kind === "string" ? m.kind : null,
	};
}

/**
 * Group runs by `meta.loop_id`, preserving chronological order. The
 * orchestrator's position in `items` determines where the loop group
 * surfaces in the output; solo runs stay in place.
 *
 * Edge case: a loop whose orchestrator isn't in the visible window
 * (the recent-runs limit cut it off) — we surface the solvers as
 * solos rather than dropping them. Better to show the runs as
 * disconnected siblings than to lose them entirely.
 */
export function groupByLoop(items: RecentRun[]): RunGroup[] {
	const orchByLoop = new Map<string, RecentRun>();
	const solversByLoop = new Map<string, RecentRun[]>();
	// Track each loop's first appearance so the output preserves
	// chronological order (the user's mental model: groups appear
	// where they would have appeared in the flat list).
	const firstSeenIndex = new Map<string, number>();
	const soloItems: { run: RecentRun; index: number }[] = [];

	items.forEach((r, idx) => {
		const m = loopMeta(r);
		if (!m.loop_id) {
			soloItems.push({ run: r, index: idx });
			return;
		}
		if (!firstSeenIndex.has(m.loop_id)) firstSeenIndex.set(m.loop_id, idx);
		if (m.kind === "orchestrator") {
			orchByLoop.set(m.loop_id, r);
		} else {
			const arr = solversByLoop.get(m.loop_id);
			if (arr) arr.push(r);
			else solversByLoop.set(m.loop_id, [r]);
		}
	});

	// Build a positioned output: each entry carries an `index` so we
	// can sort by chronology before flattening.
	type Positioned = { group: RunGroup; index: number };
	const positioned: Positioned[] = [];

	for (const item of soloItems) {
		positioned.push({ group: { kind: "solo", run: item.run }, index: item.index });
	}
	for (const [loopId, orch] of orchByLoop) {
		const idx = firstSeenIndex.get(loopId) ?? Number.MAX_SAFE_INTEGER;
		positioned.push({
			group: {
				kind: "loop",
				orchestrator: orch,
				solvers: solversByLoop.get(loopId) ?? [],
			},
			index: idx,
		});
	}
	// Solvers without a visible orchestrator → surface as solos so
	// they don't disappear off the list. The dashboard's recent-runs
	// limit can hide the orchestrator if the loop is old enough.
	for (const [loopId, solvers] of solversByLoop) {
		if (orchByLoop.has(loopId)) continue;
		for (const s of solvers) {
			const idx = items.indexOf(s);
			positioned.push({ group: { kind: "solo", run: s }, index: idx });
		}
	}
	positioned.sort((a, b) => a.index - b.index);
	return positioned.map((p) => p.group);
}

/**
 * Sum tokens / cost / turns across an orchestrator run + every solver
 * run that shares its `loop_id`. Used by `RunListItem` to render the
 * orchestrator row with the loop's *total* spend rather than just
 * the orchestrator's tiny prompt-iteration call.
 */
export function loopRollup(orchestrator: RecentRun, solvers: RecentRun[]): {
	tokensIn: number;
	tokensOut: number;
	cost: number;
	turns: number;
} {
	let tokensIn = 0;
	let tokensOut = 0;
	let cost = 0;
	let turns = 0;
	for (const r of [orchestrator, ...solvers]) {
		const m = (r as unknown as { meta?: Record<string, unknown> }).meta ?? {};
		if (typeof m.tokens_in === "number") tokensIn += m.tokens_in;
		if (typeof m.tokens_out === "number") tokensOut += m.tokens_out;
		if (typeof m.cost_usd === "number") cost += m.cost_usd;
		// For loop turns, "iterations" is the more useful number than
		// summing per-run turns. Use the solver count as the iteration
		// counter (one solver per iteration). Falls back to summing if
		// solvers is empty.
		if (solvers.length > 0) turns = solvers.length;
		else if (typeof m.n_turns === "number") turns += m.n_turns;
	}
	return { tokensIn, tokensOut, cost, turns };
}
