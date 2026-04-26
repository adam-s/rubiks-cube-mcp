import { describe, it, expect, vi, beforeEach } from "vitest";
import { ui } from "$lib/stores/ui.svelte";

// A scriptable fake WebSocket: tests drive `onmessage` manually after capture.
class FakeWS {
	static instances: FakeWS[] = [];
	url: string;
	readyState = 1;
	onopen: ((ev: Event) => void) | null = null;
	onmessage: ((ev: MessageEvent) => void) | null = null;
	onerror: ((ev: Event) => void) | null = null;
	onclose: ((ev: CloseEvent) => void) | null = null;
	constructor(url: string) {
		this.url = url;
		FakeWS.instances.push(this);
	}
	close() {
		this.readyState = 3;
		if (this.onclose) this.onclose(new CloseEvent("close"));
	}
	send(_: string) {}
}

describe("workspace socket run_ended handling", () => {
	beforeEach(() => {
		FakeWS.instances = [];
		ui.activeRuns = new Map();
		// Stub network.
		(globalThis as any).WebSocket = FakeWS;
		(globalThis as any).fetch = vi.fn(async (url: string) => ({
			ok: true,
			json: async () => (url.includes("/active") ? [] : []),
		}));
	});

	it("removes run from ui.activeRuns when run_ended arrives", async () => {
		const { createWorkspaceSocket } = await import("$lib/realtime/socket.svelte");
		const sock = createWorkspaceSocket("default");
		const ws = FakeWS.instances[0];
		expect(ws).toBeTruthy();
		ws.onopen?.(new Event("open"));

		const started = {
			type: "run_started",
			run_id: "r1",
			workspace: "default",
			session_id: "s1",
			meta: {},
		};
		ws.onmessage?.(new MessageEvent("message", { data: JSON.stringify(started) }));
		expect(ui.activeRuns.has("r1")).toBe(true);

		const ended = {
			type: "run_ended",
			run_id: "r1",
			workspace: "default",
			session_id: "s1",
		};
		ws.onmessage?.(new MessageEvent("message", { data: JSON.stringify(ended) }));
		expect(ui.activeRuns.has("r1")).toBe(false);
		sock.disconnect();
	});

	it("drops stale refresh response when workspace selection changed", async () => {
		// Simulate rapid A -> B switch: A's refresh is in-flight, user selects
		// B, A's response lands -- it must NOT overwrite ui.activeRuns.
		let resolveActive: ((v: { ok: boolean; json: () => Promise<unknown> }) => void) | null = null;
		(globalThis as any).fetch = vi.fn(async (url: string) => {
			if (url.includes("/active")) {
				return new Promise((r) => {
					resolveActive = r as typeof resolveActive;
				});
			}
			return { ok: true, json: async () => [] };
		});

		ui.selectedWorkspaceId = "A";
		const { createWorkspaceSocket } = await import("$lib/realtime/socket.svelte");
		const sockA = createWorkspaceSocket("A");
		const wsA = FakeWS.instances[0];
		wsA.onopen?.(new Event("open"));
		// refresh() is now awaiting the /active fetch.

		// User switches to B before A's response arrives.
		ui.selectedWorkspaceId = "B";
		// Pre-seed B's runs to assert they are NOT clobbered.
		ui.activeRuns = new Map([
			["b1", { run_id: "b1", workspace: "B", session_id: "s", kind: "openai", started_ns: 1, parent_run_id: null, sweep_id: null, meta: {} }],
		]);

		// Now A's /active resolves with an A-run -- must be dropped.
		resolveActive!({
			ok: true,
			json: async () => [
				{ run_id: "a1", workspace: "A", session_id: "s", kind: "openai", started_ns: 0, parent_run_id: null, sweep_id: null, meta: {} },
			],
		});
		// Yield so the awaited Promise.all settles.
		await new Promise((r) => setTimeout(r, 0));

		expect(ui.activeRuns.has("a1")).toBe(false);
		expect(ui.activeRuns.has("b1")).toBe(true);
		sockA.disconnect();
		ui.selectedWorkspaceId = null;
	});

	it("uses msg.kind from run_started rather than hardcoding 'openai'", async () => {
		const { createWorkspaceSocket } = await import("$lib/realtime/socket.svelte");
		const sock = createWorkspaceSocket("default");
		const ws = FakeWS.instances[0];
		ws.onopen?.(new Event("open"));

		const started = {
			type: "run_started",
			run_id: "r-anthropic",
			workspace: "default",
			session_id: "s1",
			kind: "anthropic",
			meta: { provider: "anthropic", model: "claude" },
		};
		ws.onmessage?.(new MessageEvent("message", { data: JSON.stringify(started) }));
		expect(ui.activeRuns.get("r-anthropic")?.kind).toBe("anthropic");
		sock.disconnect();
	});

	it("falls back to 'unknown' kind when run_started omits kind", async () => {
		const { createWorkspaceSocket } = await import("$lib/realtime/socket.svelte");
		const sock = createWorkspaceSocket("default");
		const ws = FakeWS.instances[0];
		ws.onopen?.(new Event("open"));

		const started = {
			type: "run_started",
			run_id: "r-bare",
			workspace: "default",
			session_id: "s1",
			meta: {},
		};
		ws.onmessage?.(new MessageEvent("message", { data: JSON.stringify(started) }));
		expect(ui.activeRuns.get("r-bare")?.kind).toBe("unknown");
		sock.disconnect();
	});
});
