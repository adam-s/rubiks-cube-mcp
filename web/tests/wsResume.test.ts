/**
 * Mutation regressions for the WorkspaceSocket resume contract.
 *
 * Two surviving mutants prompted these:
 *
 * 1. WorkspaceSocket reconnect must include `since_epoch` / `since_seq`
 *    drawn from the last seq-bearing message. A mutant that always
 *    builds the URL without resume params would silently degrade to
 *    "snapshot every reconnect" with no test failure.
 *
 * 2. A `resync` message from the server must call `invalidate.all()` so
 *    the typed counters bump (not just the legacy `ui.bumpReload()`).
 *    A mutant that only bumps `reloadVersion` would leave per-domain
 *    caches stale on cross-tab CRUD storms.
 */

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { ui } from "$lib/stores/ui.svelte";
import { invalidate } from "$lib/stores/invalidate.svelte";

// Scriptable fake WebSocket — same pattern as realtime.test.ts.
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

beforeEach(() => {
	FakeWS.instances = [];
	ui.activeRuns = new Map();
	(globalThis as { WebSocket: typeof WebSocket }).WebSocket =
		FakeWS as unknown as typeof WebSocket;
	(globalThis as { fetch: typeof fetch }).fetch = vi.fn(async () =>
		({ ok: true, json: async () => [] }) as unknown as Response,
	) as unknown as typeof fetch;
});

afterEach(() => {
	vi.useRealTimers();
});

describe("WorkspaceSocket reconnect carries resume params", () => {
	it("first connect has no since_epoch/since_seq", async () => {
		const { createWorkspaceSocket } = await import("$lib/realtime/socket.svelte");
		const sock = createWorkspaceSocket("default");
		const ws1 = FakeWS.instances[0];
		expect(ws1).toBeTruthy();
		expect(ws1.url).not.toMatch(/since_epoch=/);
		expect(ws1.url).not.toMatch(/since_seq=/);
		sock.disconnect();
	});

	it("reconnect URL includes since_epoch and since_seq from last stamped message", async () => {
		vi.useFakeTimers();
		const { createWorkspaceSocket } = await import("$lib/realtime/socket.svelte");
		const sock = createWorkspaceSocket("default");
		const ws1 = FakeWS.instances[0];
		ws1.onopen?.(new Event("open"));

		// Simulate the server stamping a workspace message with epoch+seq.
		ws1.onmessage?.({
			data: JSON.stringify({
				type: "run_started",
				run_id: "r1",
				workspace: "default",
				session_id: "s1",
				kind: "fake",
				meta: {},
				epoch: "ep-abc",
				seq: 42,
				ts_ns: 1_700_000_000_000_000_000,
			}),
		} as MessageEvent);

		// Force a disconnect; reconnect runs after the backoff timer.
		ws1.close();
		await vi.advanceTimersByTimeAsync(3500);

		const ws2 = FakeWS.instances[1];
		expect(ws2).toBeTruthy();
		expect(ws2.url).toContain("since_epoch=ep-abc");
		expect(ws2.url).toContain("since_seq=42");

		sock.disconnect();
	});

	it("epoch change drops lastSeq so the next reconnect uses the new epoch", async () => {
		vi.useFakeTimers();
		const { createWorkspaceSocket } = await import("$lib/realtime/socket.svelte");
		const sock = createWorkspaceSocket("default");
		const ws1 = FakeWS.instances[0];
		ws1.onopen?.(new Event("open"));

		// Server stamps under epoch A.
		ws1.onmessage?.({
			data: JSON.stringify({
				type: "run_started",
				run_id: "r1",
				workspace: "default",
				session_id: "s1",
				kind: "fake",
				meta: {},
				epoch: "epoch-A",
				seq: 7,
				ts_ns: 1,
			}),
		} as MessageEvent);
		// Server restarted; new epoch B with a fresh seq=1.
		ws1.onmessage?.({
			data: JSON.stringify({
				type: "run_ended",
				run_id: "r1",
				workspace: "default",
				session_id: "s1",
				epoch: "epoch-B",
				seq: 1,
				ts_ns: 2,
			}),
		} as MessageEvent);

		ws1.close();
		await vi.advanceTimersByTimeAsync(3500);
		const ws2 = FakeWS.instances[1];
		expect(ws2.url).toContain("since_epoch=epoch-B");
		expect(ws2.url).toContain("since_seq=1");
		expect(ws2.url).not.toContain("epoch-A");

		sock.disconnect();
	});
});

describe("WorkspaceSocket processes messages inside a resume bracket", () => {
	// Server-side tests prove the replay payload is *emitted*. Client-side
	// tests prove the reconnect URL carries resume params. Without this
	// test, a client that opened the right URL and bracketed the replay
	// correctly but silently dropped the messages between
	// `resume_start` and `resume_end` would survive both layers.
	it("activeRuns reflects run_started messages received between resume_start and resume_end", async () => {
		const { createWorkspaceSocket } = await import("$lib/realtime/socket.svelte");
		const sock = createWorkspaceSocket("default");
		const ws = FakeWS.instances[0];
		ws.onopen?.(new Event("open"));

		const send = (m: unknown) =>
			ws.onmessage?.({ data: JSON.stringify(m) } as MessageEvent);

		// Server stamps the resume bracket and a replayed run_started
		// message in between.
		send({ type: "resume_start", epoch: "ep", from_seq: 5 });
		send({
			type: "run_started",
			epoch: "ep",
			seq: 5,
			ts_ns: 1,
			run_id: "replayed-r1",
			workspace: "default",
			session_id: "s1",
			kind: "fake",
			meta: {},
		});
		send({ type: "resume_end", epoch: "ep", seq: 5 });

		// The replayed message must have been processed exactly as a live
		// one — `ui.activeRuns` must contain the run.
		expect(ui.activeRuns.has("replayed-r1")).toBe(true);
		const meta = ui.activeRuns.get("replayed-r1");
		expect(meta?.workspace).toBe("default");
		expect(meta?.session_id).toBe("s1");

		sock.disconnect();
	});

	it("typed invalidator bumps for replayed prompt_changed inside a resume bracket", async () => {
		const { createWorkspaceSocket } = await import("$lib/realtime/socket.svelte");
		const beforePrompts = invalidate.prompts.get("default");

		const sock = createWorkspaceSocket("default");
		const ws = FakeWS.instances[0];
		ws.onopen?.(new Event("open"));
		const send = (m: unknown) =>
			ws.onmessage?.({ data: JSON.stringify(m) } as MessageEvent);

		send({ type: "resume_start", epoch: "ep", from_seq: 1 });
		send({
			type: "prompt_changed",
			epoch: "ep",
			seq: 1,
			ts_ns: 1,
			workspace: "default",
			prompt_id: "p-replayed",
			head_version_id: "v3",
		});
		send({ type: "resume_end", epoch: "ep", seq: 1 });

		// Bumping the typed counter is the load-bearing side-effect: a
		// silent-drop bug here would leave the prompts cache stale.
		expect(invalidate.prompts.get("default")).toBeGreaterThan(beforePrompts);

		sock.disconnect();
	});
});

describe("WorkspaceSocket resync triggers typed invalidation", () => {
	it("resync message bumps every typed counter", async () => {
		const { createWorkspaceSocket } = await import("$lib/realtime/socket.svelte");
		const beforeWorkspaces = invalidate.workspaces.value;
		const beforePrompts = invalidate.prompts.get("default");
		const beforeAgents = invalidate.agents.get("default");
		const beforeRuns = invalidate.runs.get("default");
		const beforeNotes = invalidate.notes.get("any-run-id");

		const sock = createWorkspaceSocket("default");
		const ws = FakeWS.instances[0];
		ws.onopen?.(new Event("open"));

		ws.onmessage?.({
			data: JSON.stringify({
				type: "resync",
				epoch: "fresh-epoch",
				seq: 0,
				reason: "fresh",
			}),
		} as MessageEvent);

		// Every typed counter must move — that's the contract `resync`
		// satisfies for downstream caches that opt into per-domain
		// invalidation instead of the legacy reloadVersion.
		expect(invalidate.workspaces.value).toBeGreaterThan(beforeWorkspaces);
		expect(invalidate.prompts.get("default")).toBeGreaterThan(beforePrompts);
		expect(invalidate.agents.get("default")).toBeGreaterThan(beforeAgents);
		expect(invalidate.runs.get("default")).toBeGreaterThan(beforeRuns);
		expect(invalidate.notes.get("any-run-id")).toBeGreaterThan(beforeNotes);

		sock.disconnect();
	});
});
