import { describe, it, expect, vi } from "vitest";
import { AgentStore } from "$lib/assets/AgentStore";

function fakeFetch(impl: (url: string, init?: RequestInit) => Response | Promise<Response>) {
	return vi.fn(async (url: string, init?: RequestInit) => impl(url, init)) as unknown as typeof fetch;
}

const A = {
	id: "a1", name: "n", provider: "openai", model: null, tool_set: null,
	prompt_id: null, default_config: {}, kind: "solver", created_ns: 0, updated_ns: 0,
};

describe("AgentStore", () => {
	it("list() GETs /api/workspaces/{w}/agents", async () => {
		const f = fakeFetch(() => ({ ok: true, json: async () => [A] }) as unknown as Response);
		const s = new AgentStore(f);
		const xs = await s.list({ workspace: "default" });
		expect(xs.length).toBe(1);
		expect((f as unknown as { mock: { calls: unknown[][] } }).mock.calls[0][0]).toBe("/api/workspaces/default/agents");
	});

	it("put() POSTs to /api/workspaces/{w}/agents with the agent body", async () => {
		let captured: { url: string; init: RequestInit } | null = null;
		const f = fakeFetch((url, init) => {
			captured = { url, init: init ?? {} };
			return { ok: true, json: async () => A } as unknown as Response;
		});
		const s = new AgentStore(f);
		await s.put({ workspace: "default", agent: { name: "n", provider: "openai" } });
		expect(captured!.url).toBe("/api/workspaces/default/agents");
		expect(captured!.init.method).toBe("POST");
		expect(JSON.parse(captured!.init.body as string)).toEqual({ name: "n", provider: "openai" });
	});

	it("update() PATCHes /api/workspaces/{w}/agents/{id}", async () => {
		let captured: { url: string; init: RequestInit } | null = null;
		const f = fakeFetch((url, init) => {
			captured = { url, init: init ?? {} };
			return { ok: true, json: async () => A } as unknown as Response;
		});
		const s = new AgentStore(f);
		await s.update("a1", { model: "gpt-4o" }, { workspace: "default" });
		expect(captured!.url).toBe("/api/workspaces/default/agents/a1");
		expect(captured!.init.method).toBe("PATCH");
	});

	it("get() throws on 404", async () => {
		const f = fakeFetch(() => ({ ok: false, status: 404, text: async () => "x" }) as unknown as Response);
		const s = new AgentStore(f);
		await expect(s.get("a1", { workspace: "default" })).rejects.toMatchObject({ status: 404 });
	});
});
