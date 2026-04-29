import { describe, it, expect, vi } from "vitest";
import {
	worstCaseCost,
	cartesian,
	buildLaunchSpec,
	buildPricing,
	type PricingMap,
	type BuildSpecInput,
} from "$lib/launcher/estimate";
import type { ModelInfo } from "$lib/api";
import { RunStore } from "$lib/assets/RunStore";

// Minimal fixture mirroring the /api/models response shape. Only the
// fields buildPricing reads are filled out; capabilities/series_color
// are tagged so the fixture stays type-correct without coupling tests
// to fields they don't exercise.
function model(id: string, family: string, inUsd: number, outUsd: number, aliases: string[] = []): ModelInfo {
	return {
		id, family, display_name: id, aliases,
		pricing: { input_per_million_usd: inUsd, output_per_million_usd: outUsd, cached_input_per_million_usd: null },
		capabilities: { text: true, thinking: false, streaming: true, parallel_tools: true, structured_output: true, cache_input: false },
		series_color: "--series-1", notes: "",
	};
}

const FIXTURE_MODELS: ModelInfo[] = [
	model("gpt-4o-mini", "openai", 0.15, 0.6, ["mini"]),
	model("claude-haiku-4-5", "anthropic", 1.0, 5.0, ["haiku"]),
];
const PRICING: PricingMap = buildPricing(FIXTURE_MODELS);

const baseInput: BuildSpecInput = {
	workspace: "default",
	mode: "single",
	agentId: "",
	provider: "fake",
	model: "",
	promptId: "",
	promptVersionId: "",
	promptText: "",
	fakeScenario: "perfect",
	maxTurns: 5,
	budget: 0.05,
	seed: 42,
	axes: [],
};

describe("launcher estimate helpers", () => {
	it("worstCaseCost returns null for unpriced model (estimate unavailable)", () => {
		expect(worstCaseCost({ model: "made-up", prompt: "x", turns: 3, pricing: PRICING })).toBeNull();
	});

	it("worstCaseCost is positive for priced models", () => {
		const c = worstCaseCost({ model: "gpt-4o-mini", prompt: "hello", turns: 5, pricing: PRICING });
		expect(c! > 0).toBe(true);
	});

	it("buildPricing exposes both canonical id and aliases", () => {
		// Aliases pricing-equivalent so callers can pass either form.
		expect(PRICING["claude-haiku-4-5"]).toEqual([1.0, 5.0]);
		expect(PRICING["haiku"]).toEqual([1.0, 5.0]);
		expect(PRICING["mini"]).toEqual([0.15, 0.6]);
	});

	it("cartesian of model:[a,b] seed:[1,2,3] is 6 combos", () => {
		const combos = cartesian({ model: ["a", "b"], seed: ["1", "2", "3"] });
		expect(combos.length).toBe(6);
	});

	it("cartesian of empty axes is empty", () => {
		expect(cartesian({})).toEqual([]);
	});
});

describe("buildLaunchSpec", () => {
	it("Single mode: emits provider/fake_scenario, no axes", () => {
		const spec = buildLaunchSpec(baseInput);
		expect(spec.workspace).toBe("default");
		expect(spec.provider).toBe("fake");
		expect(spec.fake_scenario).toBe("perfect");
		expect(spec.fake_seed).toBe(42);
		expect(spec.max_turns).toBe(5);
		expect(spec.config_override).toMatchObject({ max_turns: 5, budget: 0.05, seed: 42 });
		expect(spec.axes).toBeUndefined();
	});

	it("Sweep mode: parses axes, emits cartesian-friendly axes object", () => {
		const spec = buildLaunchSpec({
			...baseInput,
			mode: "sweep",
			axes: [
				{ name: "model", values: "a, b" },
				{ name: "seed", values: "1, 2, 3" },
			],
		});
		expect(spec.axes).toEqual({ model: ["a", "b"], seed: ["1", "2", "3"] });
		const combos = cartesian(spec.axes as Record<string, unknown[]>);
		expect(combos.length).toBe(6);
	});

	it("agent mode: passes agent_id, drops adhoc fields", () => {
		const spec = buildLaunchSpec({ ...baseInput, agentId: "agent-1" });
		expect(spec.agent_id).toBe("agent-1");
		expect(spec.provider).toBeUndefined();
		expect(spec.fake_scenario).toBeUndefined();
	});
});

describe("RunStore.launch", () => {
	it("posts to /api/workspaces/<w>/runs with the constructed spec", async () => {
		const fetchSpy = vi.fn(async () => ({
			ok: true,
			json: async () => [{ run_id: "r1", workspace: "default", session_id: "s", sweep_id: null }],
		})) as unknown as typeof fetch;
		const spec = buildLaunchSpec(baseInput);
		const store = new RunStore(fetchSpy);
		await store.launch(spec.workspace, spec);
		const calls = (fetchSpy as unknown as { mock: { calls: unknown[][] } }).mock.calls;
		expect(calls.length).toBe(1);
		const [url, init] = calls[0] as [string, RequestInit];
		expect(url).toBe("/api/workspaces/default/runs");
		expect(init.method).toBe("POST");
		expect(JSON.parse(init.body as string)).toEqual(spec);
	});
});

// The provider-options and sweep-cap behaviors used to be checked here by
// regex against the .svelte source. Source-text grepping is satisfied by
// dead markup, broken bindings, or a disabled expression that renders to
// `false`. Both assertions moved to web/e2e/launcher-dialog.spec.ts where a
// real browser renders the dialog (bits-ui Dialog.Root portals into the
// document body, which happy-dom struggles with) and exercises the actual
// behavior the user sees.
