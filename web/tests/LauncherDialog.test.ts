import { describe, it, expect, vi } from "vitest";
import {
	worstCaseCost,
	cartesian,
	buildLaunchSpec,
	PRICING,
	type BuildSpecInput,
} from "$lib/launcher/estimate";
import { RunStore } from "$lib/assets/RunStore";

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
		expect(worstCaseCost({ model: "made-up", prompt: "x", turns: 3 })).toBeNull();
	});

	it("worstCaseCost is positive for priced models", () => {
		const c = worstCaseCost({ model: "gpt-4o-mini", prompt: "hello", turns: 5 });
		expect(c! > 0).toBe(true);
	});

	it("PRICING table contains documented entries", () => {
		expect(PRICING["haiku-4.5"]).toEqual([1.0, 5.0]);
		expect(PRICING["gpt-4o"]).toEqual([2.5, 10.0]);
	});

	it("cartesian of model:[a,b] seed:[1,2,3] is 6 combos", () => {
		const combos = cartesian({ model: ["a", "b"], seed: [1, 2, 3] });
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

import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";
import { MAX_SWEEP_COMBOS } from "$lib/launcher/estimate";

const __dirname = dirname(fileURLToPath(import.meta.url));
const dialogSource = readFileSync(
	resolve(__dirname, "../src/lib/components/launcher/LauncherDialog.svelte"),
	"utf-8",
);

describe("LauncherDialog provider options + sweep cap (source-level)", () => {
	it("provider dropdown contains exactly fake | openai | claude_code", () => {
		const block = dialogSource.match(
			/data-testid="provider-select"[\s\S]*?<\/select>/,
		);
		expect(block).toBeTruthy();
		const values = [...block![0].matchAll(/<option value="([^"]+)"/g)].map(
			(m) => m[1],
		);
		expect(values).toEqual(["fake", "openai", "claude_code"]);
	});

	it("submit button is disabled when sweep count exceeds the cap", () => {
		expect(dialogSource).toMatch(/sweepCount\s*>\s*MAX_SWEEP_COMBOS/);
		// disabled expression on the launch-submit button must reference the cap.
		const submitBlock = dialogSource.match(
			/data-testid="launch-submit"[\s\S]{0,400}/,
		);
		expect(submitBlock).toBeTruthy();
		const ctxBefore = dialogSource.slice(
			Math.max(0, dialogSource.indexOf('data-testid="launch-submit"') - 400),
			dialogSource.indexOf('data-testid="launch-submit"') + 200,
		);
		expect(ctxBefore).toMatch(/MAX_SWEEP_COMBOS/);
		expect(MAX_SWEEP_COMBOS).toBe(64);
	});
});
