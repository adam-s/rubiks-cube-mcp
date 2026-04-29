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

	it("updateScalars() PUTs the full scalars triple", async () => {
		// Contract change: the backend's NotesScalarsUpdate schema has
		// defaults for every field, so a partial body silently clobbers
		// the absent ones. The TS type now requires the full triple from
		// callers; this test pins that the body sent matches what the
		// caller passed in (no field sneaks in or drops out).
		let captured: { url: string; init: RequestInit } | null = null;
		const f = fakeFetch((url, init) => {
			captured = { url, init: init ?? {} };
			return { ok: true, json: async () => ({ ...NOTES, label: "hi", updated_ns: 1 }) } as unknown as Response;
		});
		const s = new RunStore(f);
		const out = await s.updateScalars("ws", "sess", "r1", { label: "hi", tags: ["t1"], score: 0.5 });
		expect(captured!.url).toBe("/api/workspaces/ws/sessions/sess/runs/r1/notes");
		expect(captured!.init.method).toBe("PUT");
		expect(JSON.parse(captured!.init.body as string)).toEqual({ label: "hi", tags: ["t1"], score: 0.5 });
		expect(out.label).toBe("hi");
	});

	it("updateScalars() sends If-Match after a prior write registers an ETag", async () => {
		const calls: { url: string; init: RequestInit }[] = [];
		let counter = 1;
		const f = fakeFetch((url, init) => {
			calls.push({ url, init: init ?? {} });
			const body = JSON.parse((init?.body as string) ?? "{}");
			return {
				ok: true,
				json: async () => ({ ...NOTES, ...body, updated_ns: counter++ }),
			} as unknown as Response;
		});
		const s = new RunStore(f);
		await s.updateScalars("ws", "sess", "r1", { label: "v1", tags: [], score: null });
		await s.updateScalars("ws", "sess", "r1", { label: "v2", tags: [], score: null });
		// First PUT: no ETag (first write). Second PUT: If-Match = first response's updated_ns.
		const headers1 = (calls[0].init.headers ?? {}) as Record<string, string>;
		const headers2 = (calls[1].init.headers ?? {}) as Record<string, string>;
		expect(headers1["If-Match"]).toBeUndefined();
		expect(headers2["If-Match"]).toBe("1");
	});

	it("updateScalars() on 412 refreshes ETag and retries with the user's partial (not the server's stale body)", async () => {
		// The 412 detail returns the current server-side body so the
		// client can re-merge or display it — but the retry must still
		// carry the *user's pending edit*, not the server's `notes`.
		// Otherwise a 412 silently throws away the user's change.
		const calls: { url: string; init: RequestInit }[] = [];
		const f = vi.fn(async (url: string, init?: RequestInit) => {
			calls.push({ url, init: init ?? {} });
			if (calls.length === 1) {
				const body = JSON.stringify({
					detail: {
						current_updated_ns: 99,
						notes: {
							...NOTES,
							// Server-side body is intentionally distinct from the
							// user's pending edit so the retry assertion below
							// can tell which one was sent.
							label: "server-side-stale-body",
							tags: ["server-tag"],
							score: 0.42,
							updated_ns: 99,
						},
					},
				});
				return { ok: false, status: 412, text: async () => body } as unknown as Response;
			}
			return {
				ok: true,
				json: async () => ({ ...NOTES, label: "user-edit", updated_ns: 100 }),
			} as unknown as Response;
		}) as unknown as typeof fetch;
		const s = new RunStore(f);
		const out = await s.updateScalars("ws", "sess", "r1", {
			label: "user-edit",
			tags: ["user-tag"],
			score: null,
		});
		expect(out.label).toBe("user-edit");
		expect(calls.length).toBe(2);

		// The retry's If-Match comes from the 412's `current_updated_ns`.
		const headers2 = (calls[1].init.headers ?? {}) as Record<string, string>;
		expect(headers2["If-Match"]).toBe("99");

		// Body assertion is the load-bearing one: the retry MUST carry the
		// user's full triple (label/tags/score from their pending edit),
		// not the server's stale `notes` object from the 412 detail.
		// Without this check, a client mutation that posted the server
		// body back would still pass the round-trip test.
		const retryBody = JSON.parse(calls[1].init.body as string);
		expect(retryBody).toEqual({ label: "user-edit", tags: ["user-tag"], score: null });
		expect(retryBody.label).not.toBe("server-side-stale-body");
		expect(retryBody.tags).not.toContain("server-tag");
	});

	it("updateScalars() dedupes identical consecutive payloads within 300ms", async () => {
		const f = fakeFetch(() => ({ ok: true, json: async () => NOTES }) as unknown as Response);
		const s = new RunStore(f);
		const p1 = s.updateScalars("ws", "sess", "r1", { label: "same", tags: [], score: null });
		const p2 = s.updateScalars("ws", "sess", "r1", { label: "same", tags: [], score: null });
		await Promise.all([p1, p2]);
		expect((f as unknown as { mock: { calls: unknown[][] } }).mock.calls.length).toBe(1);
	});

	it("appendComment() POSTs to /comments", async () => {
		let captured: { url: string; init: RequestInit } | null = null;
		const f = fakeFetch((url, init) => {
			captured = { url, init: init ?? {} };
			return {
				ok: true,
				json: async () => ({ ...NOTES, comments: [{ ts_ns: 1, author: "u", body: "hi" }] }),
			} as unknown as Response;
		});
		const s = new RunStore(f);
		const out = await s.appendComment("ws", "sess", "r1", { ts_ns: 1, author: "u", body: "hi" });
		expect(captured!.url).toBe("/api/workspaces/ws/sessions/sess/runs/r1/notes/comments");
		expect(captured!.init.method).toBe("POST");
		expect(JSON.parse(captured!.init.body as string)).toEqual({ ts_ns: 1, author: "u", body: "hi" });
		expect(out.comments.length).toBe(1);
	});

	it("deleteComment() DELETEs /comments/{ts_ns}", async () => {
		let captured: { url: string; init: RequestInit } | null = null;
		const f = fakeFetch((url, init) => {
			captured = { url, init: init ?? {} };
			return { ok: true, json: async () => NOTES } as unknown as Response;
		});
		const s = new RunStore(f);
		await s.deleteComment("ws", "sess", "r1", 42);
		expect(captured!.url).toBe("/api/workspaces/ws/sessions/sess/runs/r1/notes/comments/42");
		expect(captured!.init.method).toBe("DELETE");
	});

	it("notes(runId) throws on 404", async () => {
		const f = fakeFetch(() => ({ ok: false, status: 404, text: async () => "x" }) as unknown as Response);
		const s = new RunStore(f);
		await expect(s.notes("ws", "sess", "missing")).rejects.toMatchObject({ status: 404 });
	});
});
