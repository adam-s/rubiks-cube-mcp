import { describe, it, expect, vi } from "vitest";
import { PromptStore } from "$lib/assets/PromptStore";

function fakeFetch(impl: (url: string, init?: RequestInit) => Response | Promise<Response>) {
	return vi.fn(async (url: string, init?: RequestInit) => impl(url, init)) as unknown as typeof fetch;
}

describe("PromptStore", () => {
	it("list() GETs /api/workspaces/{w}/prompts", async () => {
		const f = fakeFetch(() => ({ ok: true, json: async () => [{ id: "p1", name: "n", head_version_id: "v1", version: 1 }] }) as unknown as Response);
		const s = new PromptStore(f);
		const xs = await s.list({ workspace: "default" });
		expect(xs[0].id).toBe("p1");
		expect((f as unknown as { mock: { calls: unknown[][] } }).mock.calls[0][0]).toBe("/api/workspaces/default/prompts");
	});

	it("put() POSTs to /api/workspaces/{w}/prompts and round-trips body", async () => {
		let captured: { url: string; init: RequestInit } | null = null;
		const f = fakeFetch((url, init) => {
			captured = { url, init: init ?? {} };
			return { ok: true, json: async () => ({ id: "p1", name: "n", head_version_id: "v1", versions: [] }) } as unknown as Response;
		});
		const s = new PromptStore(f);
		await s.put({ workspace: "default", prompt: { name: "n", body: "hello" } });
		expect(captured!.url).toBe("/api/workspaces/default/prompts");
		expect(captured!.init.method).toBe("POST");
		expect(JSON.parse(captured!.init.body as string)).toEqual({ name: "n", body: "hello" });
	});

	it("get() throws on 404", async () => {
		const f = fakeFetch(() => ({ ok: false, status: 404, text: async () => "x" }) as unknown as Response);
		const s = new PromptStore(f);
		await expect(s.get("p1", { workspace: "default" })).rejects.toMatchObject({ status: 404 });
	});
});
