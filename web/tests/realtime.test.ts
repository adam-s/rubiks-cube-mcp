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

describe("project socket run_ended handling", () => {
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
		const { createProjectSocket } = await import("$lib/realtime/socket.svelte");
		const sock = createProjectSocket("default");
		// Wait microtask so WS instance exists.
		const ws = FakeWS.instances[0];
		expect(ws).toBeTruthy();
		ws.onopen?.(new Event("open"));

		const started = {
			type: "run_started",
			run_id: "r1",
			project: "default",
			session_id: "s1",
			meta: {},
		};
		ws.onmessage?.(new MessageEvent("message", { data: JSON.stringify(started) }));
		expect(ui.activeRuns.has("r1")).toBe(true);

		const ended = {
			type: "run_ended",
			run_id: "r1",
			project: "default",
			session_id: "s1",
		};
		ws.onmessage?.(new MessageEvent("message", { data: JSON.stringify(ended) }));
		expect(ui.activeRuns.has("r1")).toBe(false);
		sock.disconnect();
	});
});
