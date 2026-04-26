import { describe, it, expect, vi } from "vitest";
import { RunStore } from "$lib/assets/RunStore";

function fakeFetch(impl: (url: string, init?: RequestInit) => Response | Promise<Response>) {
	return vi.fn(async (url: string, init?: RequestInit) => impl(url, init)) as unknown as typeof fetch;
}

const NOTES = {
	run_id: "r1",
	label: "",
	tags: [],
	score: null,
	comments: [],
	updated_ns: 0,
};

describe("RunStore", () => {
	it("recent() GETs /api/workspaces/{w}/runs/recent?limit=N", async () => {
		const f = fakeFetch(() => ({ ok: true, json: async () => [] }) as unknown as Response);
		const s = new RunStore(f);
		await s.recent("default", 25);
		expect((f as unknown as { mock: { calls: unknown[][] } }).mock.calls[0][0]).toBe(
			"/api/workspaces/default/runs/recent?limit=25",
		);
	});

	it("active() GETs /api/runs/active", async () => {
		const f = fakeFetch(() => ({ ok: true, json: async () => [] }) as unknown as Response);
		const s = new RunStore(f);
		await s.active();
		expect((f as unknown as { mock: { calls: unknown[][] } }).mock.calls[0][0]).toBe("/api/runs/active");
	});

	it("launch() POSTs spec to /api/workspaces/{w}/runs", async () => {
		let captured: { url: string; init: RequestInit } | null = null;
		const f = fakeFetch((url, init) => {
			captured = { url, init: init ?? {} };
			return { ok: true, json: async () => [] } as unknown as Response;
		});
		const s = new RunStore(f);
		const spec = { workspace: "default", provider: "fake" };
		await s.launch("default", spec);
		expect(captured!.url).toBe("/api/workspaces/default/runs");
		expect(captured!.init.method).toBe("POST");
		expect(JSON.parse(captured!.init.body as string)).toEqual(spec);
	});

	it("cancel() POSTs to /api/runs/{run_id}/cancel", async () => {
		let captured: { url: string; init: RequestInit } | null = null;
		const f = fakeFetch((url, init) => {
			captured = { url, init: init ?? {} };
			return { ok: true, json: async () => ({ cancelled: 1, run_id: "r1" }) } as unknown as Response;
		});
		const s = new RunStore(f);
		await s.cancel("r1");
		expect(captured!.url).toBe("/api/runs/r1/cancel");
		expect(captured!.init.method).toBe("POST");
	});

	it("notes(runId) GETs /api/runs/{id}/notes", async () => {
		const f = fakeFetch(() => ({ ok: true, json: async () => NOTES }) as unknown as Response);
		const s = new RunStore(f);
		const n = await s.notes("r1");
		expect(n.run_id).toBe("r1");
		expect((f as unknown as { mock: { calls: unknown[][] } }).mock.calls[0][0]).toBe("/api/runs/r1/notes");
	});

	it("updateNotes() PUTs payload to /api/runs/{id}/notes", async () => {
		let captured: { url: string; init: RequestInit } | null = null;
		const f = fakeFetch((url, init) => {
			captured = { url, init: init ?? {} };
			return { ok: true, json: async () => ({ ...NOTES, label: "hi" }) } as unknown as Response;
		});
		const s = new RunStore(f);
		const out = await s.updateNotes("r1", { label: "hi" });
		expect(captured!.url).toBe("/api/runs/r1/notes");
		expect(captured!.init.method).toBe("PUT");
		expect(JSON.parse(captured!.init.body as string)).toEqual({ label: "hi" });
		expect(out.label).toBe("hi");
	});

	it("notes(runId) throws on 404", async () => {
		const f = fakeFetch(() => ({ ok: false, status: 404, text: async () => "x" }) as unknown as Response);
		const s = new RunStore(f);
		await expect(s.notes("missing")).rejects.toMatchObject({ status: 404 });
	});
});
