import { describe, it, expect, vi } from "vitest";
import { ModelRegistry } from "$lib/assets/ModelRegistry";
import type { ModelInfo } from "$lib/api";

function model(id: string, family: string, aliases: string[] = []): ModelInfo {
	return {
		id, family, display_name: id, aliases,
		pricing: { input_per_million_usd: 0, output_per_million_usd: 0, cached_input_per_million_usd: null },
		capabilities: { text: true, thinking: false, streaming: false, parallel_tools: false, structured_output: false, cache_input: false },
		series_color: "--series-1", notes: "",
	};
}

const FIXTURE: ModelInfo[] = [
	model("gpt-4o-mini", "openai", ["mini"]),
	model("claude-haiku-4-5", "anthropic", ["haiku"]),
	model("fake", "fake"),
];

function makeRegistry() {
	const fetchSpy = vi.fn(async () => ({
		ok: true,
		json: async () => FIXTURE,
	})) as unknown as typeof fetch;
	return { reg: new ModelRegistry(fetchSpy), fetchSpy };
}

describe("ModelRegistry", () => {
	it("byProvider maps family→driver: openai → openai, anthropic → claude_code", async () => {
		const { reg } = makeRegistry();
		const oa = await reg.byProvider("openai");
		const cc = await reg.byProvider("claude_code");
		const fk = await reg.byProvider("fake");
		expect(oa.map((m) => m.id)).toEqual(["gpt-4o-mini"]);
		expect(cc.map((m) => m.id)).toEqual(["claude-haiku-4-5"]);
		expect(fk.map((m) => m.id)).toEqual(["fake"]);
	});

	it("resolve matches canonical id or any alias", async () => {
		const { reg } = makeRegistry();
		const list = await reg.list();
		expect(reg.resolve("gpt-4o-mini", list)?.id).toBe("gpt-4o-mini");
		expect(reg.resolve("mini", list)?.id).toBe("gpt-4o-mini");
		expect(reg.resolve("haiku", list)?.id).toBe("claude-haiku-4-5");
		expect(reg.resolve("nope", list)).toBeNull();
	});

	it("providerOf returns the driver for an alias", async () => {
		const { reg } = makeRegistry();
		const list = await reg.list();
		expect(reg.providerOf("haiku", list)).toBe("claude_code");
		expect(reg.providerOf("mini", list)).toBe("openai");
		expect(reg.providerOf("nope", list)).toBeNull();
	});

	it("list() is cached: a second call doesn't re-fetch", async () => {
		const { reg, fetchSpy } = makeRegistry();
		await reg.list();
		await reg.list();
		expect((fetchSpy as unknown as { mock: { calls: unknown[] } }).mock.calls.length).toBe(1);
	});

	it("clear() drops the cache so the next call re-fetches", async () => {
		const { reg, fetchSpy } = makeRegistry();
		await reg.list();
		reg.clear();
		await reg.list();
		expect((fetchSpy as unknown as { mock: { calls: unknown[] } }).mock.calls.length).toBe(2);
	});
});
