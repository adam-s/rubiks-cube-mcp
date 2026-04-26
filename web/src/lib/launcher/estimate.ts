// keep in sync with control.py (_MAX_SWEEP_COMBOS)
export const MAX_SWEEP_COMBOS = 64;

export const PRICING: Record<string, [number, number]> = {
	"haiku-4.5": [1.0, 5.0],
	"sonnet-4.6": [3.0, 15.0],
	"opus-4.7": [15.0, 75.0],
	"gpt-4o-mini": [0.15, 0.6],
	"gpt-4o": [2.5, 10.0],
	"gpt-5": [1.25, 10.0],
	"claude-haiku-4-5": [1.0, 5.0],
	"claude-sonnet-4-6": [3.0, 15.0],
	"claude-opus-4-7": [15.0, 75.0],
};

export function worstCaseCost(opts: {
	model: string | null | undefined;
	prompt: string;
	turns: number;
}): number | null {
	if (!opts.model || !(opts.model in PRICING)) return null;
	const [inPer1M, outPer1M] = PRICING[opts.model];
	const inputTokens = Math.ceil(opts.prompt.length / 4) + 500 + 200 * opts.turns;
	const outputTokens = 512 * opts.turns;
	return (inputTokens * inPer1M) / 1e6 + (outputTokens * outPer1M) / 1e6;
}

export interface BuildSpecInput {
	workspace: string;
	mode: "single" | "sweep";
	agentId: string;
	provider: string;
	model: string;
	promptId: string;
	promptVersionId: string;
	promptText: string;
	fakeScenario: string;
	maxTurns: number;
	budget: number;
	seed: number | null;
	axes: { name: string; values: string }[];
}

function parseValues(raw: string): string[] {
	return raw.split(",").map((s) => s.trim()).filter(Boolean);
}

export function buildLaunchSpec(input: BuildSpecInput): import("$lib/api").LaunchSpec {
	const config_override: Record<string, unknown> = {
		max_turns: input.maxTurns,
		budget: input.budget,
	};
	if (input.seed !== null) config_override.seed = input.seed;

	const spec: import("$lib/api").LaunchSpec = {
		workspace: input.workspace,
		config_override,
		max_turns: input.maxTurns,
	};

	if (input.agentId === "__adhoc__" || !input.agentId) {
		spec.provider = input.provider;
		if (input.provider === "fake") spec.fake_scenario = input.fakeScenario;
		if (input.model) spec.model = input.model;
		if (input.promptId) spec.prompt_id = input.promptId;
		if (input.promptVersionId) spec.prompt_version_id = input.promptVersionId;
		if (input.promptText) spec.prompt_text = input.promptText;
	} else {
		spec.agent_id = input.agentId;
		if (input.promptVersionId) spec.prompt_version_id = input.promptVersionId;
	}
	if (input.seed !== null) spec.fake_seed = input.seed;

	if (input.mode === "sweep") {
		const axesObj: Record<string, string[]> = {};
		for (const a of input.axes) {
			const vals = parseValues(a.values);
			if (a.name && vals.length > 0) axesObj[a.name] = vals;
		}
		if (Object.keys(axesObj).length > 0) spec.axes = axesObj;
	}
	return spec;
}

export function cartesian<T>(axes: Record<string, T[]>): Record<string, T>[] {
	const keys = Object.keys(axes);
	if (keys.length === 0) return [];
	let acc: Record<string, T>[] = [{}];
	for (const k of keys) {
		const vals = axes[k];
		if (!vals || vals.length === 0) continue;
		const next: Record<string, T>[] = [];
		for (const a of acc) {
			for (const v of vals) {
				next.push({ ...a, [k]: v });
			}
		}
		acc = next;
	}
	return acc;
}
