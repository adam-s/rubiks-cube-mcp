import type { RecentRun } from "$lib/api";

export interface VersionStat {
	n: number;
	solved: number;
	cost: number;
	costN: number;
}

// Filter recent runs to those whose `meta.prompt_id` matches `promptId`.
// `runStore.recent()` already returns the meta dict; this just reads it.
export function runsForPrompt(runs: RecentRun[], promptId: string): RecentRun[] {
	return runs.filter((r) => {
		const m = r.meta;
		return typeof m?.prompt_id === "string" && m.prompt_id === promptId;
	});
}

// Aggregate runs by prompt_version_id. Returns a map keyed by version id
// with run count, solved count, and average cost (across runs that
// reported a numeric cost — `costN` separates the denominator).
export function versionStats(runs: RecentRun[]): Map<string, VersionStat> {
	const map = new Map<string, VersionStat>();
	for (const r of runs) {
		const m = r.meta;
		const vid = typeof m?.prompt_version_id === "string" ? m.prompt_version_id : null;
		if (!vid) continue;
		const e = map.get(vid) ?? { n: 0, solved: 0, cost: 0, costN: 0 };
		e.n++;
		if (r.status === "solved") e.solved++;
		if (typeof m?.cost_usd === "number") {
			e.cost += m.cost_usd as number;
			e.costN++;
		}
		map.set(vid, e);
	}
	return map;
}

// Roll a per-version map up to a single prompt-level summary. Used by
// the prompt list to render "12 runs · 50% solved" chips.
export interface PromptRollup {
	n: number;
	solved: number;
	cost: number;
	costN: number;
}

export function rollupStats(stats: Map<string, VersionStat>): PromptRollup {
	let n = 0,
		solved = 0,
		cost = 0,
		costN = 0;
	for (const v of stats.values()) {
		n += v.n;
		solved += v.solved;
		cost += v.cost;
		costN += v.costN;
	}
	return { n, solved, cost, costN };
}

// Format a stat into the chip the UI shows: "12 runs · 50% solved · avg $0.005".
// Returns null when the bucket is empty so the caller can hide the chip.
export function formatStatsChip(stat: VersionStat | PromptRollup): string | null {
	if (stat.n === 0) return null;
	const pct = Math.round((stat.solved / stat.n) * 100);
	const avg = stat.costN === 0 ? 0 : stat.cost / stat.costN;
	const avgStr =
		avg === 0 ? "" : avg < 0.01 ? ` · avg $${avg.toFixed(4)}` : ` · avg $${avg.toFixed(3)}`;
	return `${stat.n} run${stat.n === 1 ? "" : "s"} · ${pct}% solved${avgStr}`;
}

// Structured version of `formatStatsChip` — same numbers, but split into
// slots so list rows can give each piece its own visual weight (e.g. color
// the solve%, dim the cost). `pctClass` lets CSS hook color without the
// caller reasoning about thresholds.
export type PctTone = "none" | "zero" | "some" | "all";
export interface StatsParts {
	empty: boolean;
	runs: string; // "11 runs" or "no runs"
	pct: string; // "27%" or "—"
	pctTone: PctTone;
	cost: string; // "$0.0002" or "" when no cost reported
}

export function formatStatsParts(stat: VersionStat | PromptRollup): StatsParts {
	if (stat.n === 0) {
		return { empty: true, runs: "no runs", pct: "—", pctTone: "none", cost: "" };
	}
	const pct = Math.round((stat.solved / stat.n) * 100);
	const avg = stat.costN === 0 ? 0 : stat.cost / stat.costN;
	const cost = avg === 0 ? "" : avg < 0.01 ? `$${avg.toFixed(4)}` : `$${avg.toFixed(3)}`;
	const pctTone: PctTone = stat.solved === 0 ? "zero" : pct === 100 ? "all" : "some";
	return {
		empty: false,
		runs: `${stat.n} run${stat.n === 1 ? "" : "s"}`,
		pct: `${pct}%`,
		pctTone,
		cost,
	};
}
