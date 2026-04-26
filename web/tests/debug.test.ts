import { afterEach, describe, expect, it, vi } from "vitest";
import { log, logErr, _resetForTests } from "$lib/debug";

afterEach(() => {
	_resetForTests();
	vi.useRealTimers();
	vi.unstubAllGlobals();
});

function fakeFetch(): { fn: ReturnType<typeof vi.fn>; calls: { url: string; init: RequestInit }[] } {
	const calls: { url: string; init: RequestInit }[] = [];
	const fn = vi.fn(async (url: string, init?: RequestInit) => {
		calls.push({ url, init: init ?? {} });
		return { ok: true, json: async () => ({}) } as unknown as Response;
	});
	vi.stubGlobal("fetch", fn);
	return { fn, calls };
}

describe("debug.ts batched POST adapter", () => {
	it("flushes batched lines to /api/_debug/log on timer", async () => {
		vi.useFakeTimers();
		const { calls } = fakeFetch();
		log("Shell.init", "ran", () => ({ x: 1 }));
		log("TopBar.click", "open");
		expect(calls.length).toBe(0); // not yet flushed
		await vi.advanceTimersByTimeAsync(300);
		expect(calls.length).toBe(1);
		expect(calls[0].url).toBe("/api/_debug/log");
		expect(calls[0].init.method).toBe("POST");
		const body = JSON.parse(calls[0].init.body as string) as { loc: string; msg: string }[];
		expect(body.map((l) => l.loc)).toEqual(["Shell.init", "TopBar.click"]);
	});

	it("flushes early at MAX_BATCH (32)", async () => {
		const { calls } = fakeFetch();
		for (let i = 0; i < 32; i++) log("loc", `msg ${i}`);
		// MAX_BATCH triggers an immediate flush. Wait one microtask.
		await Promise.resolve();
		await Promise.resolve();
		expect(calls.length).toBe(1);
		const body = JSON.parse(calls[0].init.body as string);
		expect(body.length).toBe(32);
	});

	it("logErr() ships level:error with stack", async () => {
		vi.useFakeTimers();
		const { calls } = fakeFetch();
		try {
			throw new Error("boom");
		} catch (e) {
			logErr("api", "request failed", e);
		}
		await vi.advanceTimersByTimeAsync(300);
		const body = JSON.parse(calls[0].init.body as string) as Array<{ level?: string; data?: { err?: { message?: string } } }>;
		expect(body[0].level).toBe("error");
		expect(body[0].data?.err?.message).toBe("boom");
	});

	it("network failure is silent — never throws", async () => {
		vi.useFakeTimers();
		const fetchFn = vi.fn(async () => { throw new TypeError("offline"); });
		vi.stubGlobal("fetch", fetchFn);
		log("loc", "msg");
		// Advance timers; the rejected fetch must be swallowed.
		await vi.advanceTimersByTimeAsync(300);
		expect(fetchFn).toHaveBeenCalled();
		// Test reaches this point => no unhandled rejection bubbled up.
	});
});
