import { describe, it, expect, vi, afterEach } from "vitest";
import { apiFetch, ApiError } from "$lib/api";

afterEach(() => {
	vi.unstubAllGlobals();
});

describe("apiFetch", () => {
	it("throws a clear SSR error when no fetch is available", async () => {
		// Force globalThis.fetch undefined for this assertion.
		vi.stubGlobal("fetch", undefined);
		await expect(
			apiFetch<unknown>("/x", undefined, undefined),
		).rejects.toThrowError(/no fetch available/);
	});

	it("uses the provided fetch and returns parsed JSON", async () => {
		const fakeFetch = vi.fn(async () => ({
			ok: true,
			json: async () => ({ hello: "world" }),
		})) as unknown as typeof fetch;
		const out = await apiFetch<{ hello: string }>("/y", undefined, fakeFetch);
		expect(out.hello).toBe("world");
	});

	it("throws ApiError on non-2xx", async () => {
		const fakeFetch = vi.fn(async () => ({
			ok: false,
			status: 500,
			text: async () => "boom",
		})) as unknown as typeof fetch;
		await expect(apiFetch<unknown>("/z", undefined, fakeFetch)).rejects.toBeInstanceOf(ApiError);
	});
});
