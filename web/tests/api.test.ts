import { describe, it, expect, vi, afterEach } from "vitest";
import { apiFetch, ApiError, humanizeApiError } from "$lib/api";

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

describe("humanizeApiError", () => {
	it("translates the launch-gate 403 into a prose hint", () => {
		const e = new ApiError(
			403,
			JSON.stringify({ detail: "control endpoints disabled; set RUBIKS_DASHBOARD_ALLOW_LAUNCH=1" }),
		);
		const out = humanizeApiError(e);
		expect(out).toContain("Read-only mode");
		expect(out).toContain("RUBIKS_DASHBOARD_ALLOW_LAUNCH=1");
		// Wire-format leakage is the symptom we're guarding against — the
		// dialog used to render `HTTP 403: {"detail":...}` verbatim.
		expect(out).not.toContain("HTTP 403");
		expect(out).not.toContain('"detail"');
	});

	it("extracts FastAPI `detail` from any 4xx JSON body", () => {
		const e = new ApiError(400, JSON.stringify({ detail: "id required" }));
		expect(humanizeApiError(e)).toBe("400 · id required");
	});

	it("falls back to the raw body when the body isn't JSON", () => {
		const e = new ApiError(502, "Bad Gateway");
		expect(humanizeApiError(e)).toBe("502 · Bad Gateway");
	});

	it("passes non-ApiError messages through unchanged", () => {
		// A network failure surfaces as TypeError("Failed to fetch") — we
		// must not pretend it's an HTTP status, since there is none.
		expect(humanizeApiError(new TypeError("Failed to fetch"))).toBe("Failed to fetch");
	});
});
