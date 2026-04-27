import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, cleanup } from "@testing-library/svelte";

afterEach(() => {
	cleanup();
	vi.unstubAllGlobals();
});

import PromptInspector from "$lib/components/inspector/PromptInspector.svelte";

const PROMPT = {
	id: "p1",
	name: "cube-solve-basic",
	head_version_id: "v3",
	versions: [
		{ id: "v1", name: "cube-solve-basic", body: "v1 body", variables: [], version: 1, parent_version_id: null, created_ns: 1, tags: [] },
		{ id: "v2", name: "cube-solve-basic", body: "v2 body", variables: [], version: 2, parent_version_id: "v1", created_ns: 2, tags: [] },
		{ id: "v3", name: "cube-solve-basic", body: "v3 body", variables: [], version: 3, parent_version_id: "v2", created_ns: 3, tags: ["x"] },
	],
};

beforeEach(() => {
	// Route by URL: PromptInspector fires two parallel requests on mount —
	// the prompt itself, and recent runs (used to compute per-version
	// solve-rate chips). A blanket mock that returned PROMPT for every
	// endpoint made `recentRuns.filter(...)` throw because filter doesn't
	// exist on the prompt object. Each route returns the shape the consumer
	// expects.
	vi.stubGlobal(
		"fetch",
		vi.fn(async (url: string | URL | Request) => {
			const u = typeof url === "string" ? url : url.toString();
			if (u.includes("/runs/recent")) {
				return { ok: true, json: async () => [] } as unknown as Response;
			}
			return { ok: true, json: async () => PROMPT } as unknown as Response;
		})
	);
});

describe("PromptInspector", () => {
	it("renders the version chain newest-first", async () => {
		const { findAllByTestId } = render(PromptInspector, { props: { prompt_id: "p1", workspace: "default" } });
		const rows = await findAllByTestId("version-row");
		expect(rows.length).toBe(3);
		expect(rows[0].textContent).toContain("v3");
		expect(rows[2].textContent).toContain("v1");
	});

	it("the head version is marked '(head)'", async () => {
		const { findAllByTestId } = render(PromptInspector, { props: { prompt_id: "p1", workspace: "default" } });
		const rows = await findAllByTestId("version-row");
		expect(rows[0].textContent).toContain("head");
	});

	it("PromptStore.put sends id+body POST to the prompts endpoint", async () => {
		const calls: { url: string; init: RequestInit }[] = [];
		const fakeFetch = vi.fn(async (url: string, init?: RequestInit) => {
			calls.push({ url, init: init ?? {} });
			return { ok: true, json: async () => PROMPT } as unknown as Response;
		});
		const { PromptStore } = await import("$lib/assets/PromptStore");
		const s = new PromptStore(fakeFetch as unknown as typeof fetch);
		await s.put({ workspace: "default", prompt: { id: "p1", body: "fresh body" } });
		expect(calls[0].url).toBe("/api/workspaces/default/prompts");
		expect(calls[0].init.method).toBe("POST");
		const body = JSON.parse(calls[0].init.body as string);
		expect(body.id).toBe("p1");
		expect(body.body).toBe("fresh body");
	});
});
