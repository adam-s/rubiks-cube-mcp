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

	it("notes() GETs the workspace-scoped notes path", async () => {
		const f = fakeFetch(() => ({ ok: true, json: async () => NOTES }) as unknown as Response);
		const s = new RunStore(f);
		const n = await s.notes("ws", "sess", "r1");
		expect(n.run_id).toBe("r1");
		expect((f as unknown as { mock: { calls: unknown[][] } }).mock.calls[0][0]).toBe(
			"/api/workspaces/ws/sessions/sess/runs/r1/notes",
		);
	});

	it("updateNotes() PUTs payload to the workspace-scoped notes path", async () => {
		let captured: { url: string; init: RequestInit } | null = null;
		const f = fakeFetch((url, init) => {
			captured = { url, init: init ?? {} };
			return { ok: true, json: async () => ({ ...NOTES, label: "hi" }) } as unknown as Response;
		});
		const s = new RunStore(f);
		const out = await s.updateNotes("ws", "sess", "r1", { label: "hi" });
		expect(captured!.url).toBe("/api/workspaces/ws/sessions/sess/runs/r1/notes");
		expect(captured!.init.method).toBe("PUT");
		expect(JSON.parse(captured!.init.body as string)).toEqual({ label: "hi" });
		expect(out.label).toBe("hi");
	});

	it("updateNotes() serializes concurrent edits and merges server-confirmed state", async () => {
		const calls: { url: string; init: RequestInit }[] = [];
		let resolveFirst: ((r: Response) => void) | null = null;
		const f = vi.fn(async (url: string, init?: RequestInit) => {
			calls.push({ url, init: init ?? {} });
			const body = JSON.parse((init?.body as string) ?? "{}");
			if (calls.length === 1) {
				return new Promise<Response>((r) => {
					resolveFirst = r;
				}).then(() => ({
					ok: true,
					json: async () => ({ ...NOTES, ...body }),
				}) as unknown as Response);
			}
			return ({ ok: true, json: async () => ({ ...NOTES, ...body }) }) as unknown as Response;
		}) as unknown as typeof fetch;

		const s = new RunStore(f);
		const p1 = s.updateNotes("ws", "sess", "r1", { label: "alpha" });
		const p2 = s.updateNotes("ws", "sess", "r1", { tags: ["x", "y"] });
		resolveFirst!({ ok: true, json: async () => ({ ...NOTES, label: "alpha" }) } as unknown as Response);
		const [a, b] = await Promise.all([p1, p2]);
		expect(a.label).toBe("alpha");
		expect(b.label).toBe("alpha");
		expect(b.tags).toEqual(["x", "y"]);
		expect(calls.length).toBe(2);
		expect(JSON.parse(calls[1].init.body as string)).toMatchObject({
			label: "alpha",
			tags: ["x", "y"],
		});
	});

	it("updateNotes() dedupes identical consecutive payloads within 300ms", async () => {
		const f = fakeFetch(() => ({ ok: true, json: async () => NOTES }) as unknown as Response);
		const s = new RunStore(f);
		const p1 = s.updateNotes("ws", "sess", "r1", { label: "same" });
		const p2 = s.updateNotes("ws", "sess", "r1", { label: "same" });
		await Promise.all([p1, p2]);
		expect((f as unknown as { mock: { calls: unknown[][] } }).mock.calls.length).toBe(1);
	});

	it("notes(runId) throws on 404", async () => {
		const f = fakeFetch(() => ({ ok: false, status: 404, text: async () => "x" }) as unknown as Response);
		const s = new RunStore(f);
		await expect(s.notes("ws", "sess", "missing")).rejects.toMatchObject({ status: 404 });
	});
});
