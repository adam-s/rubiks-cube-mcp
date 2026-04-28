import { describe, it, expect, beforeEach, vi } from "vitest";

// Minimal scriptable fake WebSocket — same pattern as realtime.test.ts.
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

describe("SessionSocket projections", () => {
	beforeEach(() => {
		FakeWS.instances = [];
		(globalThis as { WebSocket: typeof WebSocket }).WebSocket = FakeWS as unknown as typeof WebSocket;
	});

	it("projects events into per-run maps incrementally", async () => {
		const { createSessionSocket } = await import("$lib/realtime/socket.svelte");
		const sock = createSessionSocket("ws", "sess");
		const ws = FakeWS.instances[0];
		expect(ws).toBeTruthy();
		ws.onopen?.(new Event("open"));

		const send = (data: unknown) => {
			ws.onmessage?.({ data: JSON.stringify(data) } as MessageEvent);
		};

		send({ type: "snapshot_start" });
		send({ type: "event", run_id: "r1", event: { ts_ns: 1, kind: "run_start", run_id: "r1" } });
		send({ type: "event", run_id: "r1", event: { ts_ns: 2, kind: "tool_call", tool: "scramble", result_state: "AAA", run_id: "r1" } });
		send({ type: "event", run_id: "r1", event: { ts_ns: 3, kind: "tool_call", tool: "apply_moves", result_state: "BBB", run_id: "r1" } });
		send({ type: "event", run_id: "r2", event: { ts_ns: 4, kind: "run_start", run_id: "r2" } });
		send({ type: "event", run_id: "r1", event: { ts_ns: 5, kind: "run_end", run_id: "r1", status: "solved" } });
		send({ type: "snapshot_end" });

		// Wait one microtask so the buffered scheduleFlush() lands.
		await new Promise((r) => setTimeout(r, 150));

		// eventsByRun
		expect(sock.eventsByRun.get("r1")?.length).toBe(4);
		expect(sock.eventsByRun.get("r2")?.length).toBe(1);
		// latestFaceletByRun (folded forward)
		expect(sock.latestFaceletByRun.get("r1")).toBe("BBB");
		expect(sock.latestFaceletByRun.has("r2")).toBe(false);
		// runStatusByRun
		expect(sock.runStatusByRun.get("r1")).toBe("ended");
		expect(sock.runStatusByRun.get("r2")).toBe("running");
		// toolCallCountByRun
		expect(sock.toolCallCountByRun.get("r1")).toBe(2);
		expect(sock.toolCallCountByRun.get("r2") ?? 0).toBe(0);

		sock.disconnect();
	});

	it("resets projections on snapshot_start", async () => {
		const { createSessionSocket } = await import("$lib/realtime/socket.svelte");
		const sock = createSessionSocket("ws", "sess");
		const ws = FakeWS.instances[0];
		ws.onopen?.(new Event("open"));
		const send = (data: unknown) => {
			ws.onmessage?.({ data: JSON.stringify(data) } as MessageEvent);
		};

		send({ type: "snapshot_start" });
		send({ type: "event", run_id: "r1", event: { ts_ns: 1, kind: "run_start", run_id: "r1" } });
		send({ type: "snapshot_end" });
		await new Promise((r) => setTimeout(r, 150));
		expect(sock.eventsByRun.get("r1")?.length).toBe(1);

		// New snapshot blows everything away.
		send({ type: "snapshot_start" });
		expect(sock.eventsByRun.size).toBe(0);
		expect(sock.runStatusByRun.size).toBe(0);

		sock.disconnect();
	});
});
