import { describe, it, expect, vi, afterEach } from "vitest";
import { WorkspaceStore } from "$lib/assets/WorkspaceStore";

afterEach(() => vi.unstubAllGlobals());

function fakeFetch(impl: (url: string, init?: RequestInit) => Response | Promise<Response>) {
	const fn = vi.fn(async (url: string, init?: RequestInit) => impl(url, init));
	return fn as unknown as typeof fetch;
}

describe("WorkspaceStore", () => {
	it("list() GETs /api/workspaces and returns workspaces", async () => {
		const f = fakeFetch(() => ({ ok: true, json: async () => [{ id: "default", name: "default" }] }) as unknown as Response);
		const s = new WorkspaceStore(f);
		const list = await s.list();
		expect(list[0].id).toBe("default");
		expect((f as unknown as { mock: { calls: unknown[][] } }).mock.calls[0][0]).toBe("/api/workspaces");
	});

	it("get() GETs /api/workspaces/{id}", async () => {
		const f = fakeFetch(() => ({ ok: true, json: async () => ({ id: "wx", name: "wx" }) }) as unknown as Response);
		const s = new WorkspaceStore(f);
		const w = await s.get("wx");
		expect(w.id).toBe("wx");
		expect((f as unknown as { mock: { calls: unknown[][] } }).mock.calls[0][0]).toBe("/api/workspaces/wx");
	});

	it("create() POSTs to /api/workspaces with payload", async () => {
		let captured: { url: string; init: RequestInit } | null = null;
		const f = fakeFetch((url, init) => {
			captured = { url, init: init ?? {} };
			return { ok: true, json: async () => ({ id: "wx", name: "wx" }) } as unknown as Response;
		});
		const s = new WorkspaceStore(f);
		await s.create({ id: "wx", name: "wx" });
		expect(captured!.url).toBe("/api/workspaces");
		expect(captured!.init.method).toBe("POST");
		expect(JSON.parse(captured!.init.body as string)).toEqual({ id: "wx", name: "wx" });
	});

	it("get() throws ApiError on 404", async () => {
		const f = fakeFetch(() => ({ ok: false, status: 404, text: async () => "not found" }) as unknown as Response);
		const s = new WorkspaceStore(f);
		await expect(s.get("missing")).rejects.toMatchObject({ status: 404 });
	});
});
