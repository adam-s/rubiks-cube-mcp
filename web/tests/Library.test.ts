import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, fireEvent, cleanup } from "@testing-library/svelte";

afterEach(() => {
	cleanup();
	vi.unstubAllGlobals();
});

import LibraryList from "$lib/components/library/LibraryList.svelte";
import { ui } from "$lib/stores/ui.svelte";

const PROMPTS = [
	{ id: "p1", name: "cube-solve-basic", head_version_id: "v3", version: 3 },
	{ id: "p2", name: "cube-solve-stepwise", head_version_id: "v1", version: 1 },
];
const AGENTS = [
	{
		id: "a1",
		name: "cube-solver-openai",
		provider: "openai",
		model: "gpt-4o-mini",
		tool_set: "cube",
		prompt_id: "p1",
		default_config: {},
		kind: "solver",
		created_ns: 0,
		updated_ns: 0,
	},
];

beforeEach(() => {
	ui.selectedWorkspaceId = "default";
	ui.librarySection = "prompts";
	ui.focused = null;
});

function stubFetch(impl?: (url: string, init?: RequestInit) => unknown) {
	const fn = vi.fn(async (url: string, init?: RequestInit) => {
		if (impl) {
			const r = impl(url, init);
			if (r) return r as Response;
		}
		if (url.endsWith("/prompts")) return { ok: true, json: async () => PROMPTS } as unknown as Response;
		if (url.endsWith("/agents")) return { ok: true, json: async () => AGENTS } as unknown as Response;
		return { ok: true, json: async () => ({}) } as unknown as Response;
	});
	vi.stubGlobal("fetch", fn);
	return fn;
}

describe("LibraryList", () => {
	it("renders prompt list from API mock", async () => {
		stubFetch();
		const { findAllByTestId } = render(LibraryList);
		const rows = await findAllByTestId("prompt-row");
		expect(rows.length).toBe(2);
		expect(rows[0].textContent).toContain("cube-solve-basic");
	});

	it("clicking a prompt row sets ui.focused to {kind:'prompt', id}", async () => {
		stubFetch();
		const { findAllByTestId } = render(LibraryList);
		const rows = await findAllByTestId("prompt-row");
		await fireEvent.click(rows[0]);
		expect(ui.focused).toEqual({ kind: "prompt", id: "p1" });
	});

	it("switching to Agents tab renders agent rows with kind chip", async () => {
		stubFetch();
		const { findByTestId, findAllByTestId } = render(LibraryList);
		await fireEvent.click(await findByTestId("library-tab-agents"));
		const rows = await findAllByTestId("agent-row");
		expect(rows.length).toBe(1);
		expect(rows[0].textContent).toContain("cube-solver-openai");
		expect(rows[0].textContent).toContain("solver");
	});

	it("clicking an agent row sets ui.focused to {kind:'agent', id}", async () => {
		stubFetch();
		const { findByTestId, findAllByTestId } = render(LibraryList);
		await fireEvent.click(await findByTestId("library-tab-agents"));
		const rows = await findAllByTestId("agent-row");
		await fireEvent.click(rows[0]);
		expect(ui.focused).toEqual({ kind: "agent", id: "a1" });
	});

	it("PromptStore.put POSTs to the workspace prompts endpoint", async () => {
		const calls: { url: string; init: RequestInit }[] = [];
		const fakeFetch = vi.fn(async (url: string, init?: RequestInit) => {
			calls.push({ url, init: init ?? {} });
			return {
				ok: true,
				json: async () => ({
					id: "pNEW",
					name: "x",
					head_version_id: "v1",
					versions: [
						{ id: "v1", name: "x", body: "y", variables: [], version: 1, parent_version_id: null, created_ns: 0, tags: [] },
					],
				}),
			} as unknown as Response;
		});
		const { PromptStore } = await import("$lib/assets/PromptStore");
		const s = new PromptStore(fakeFetch as unknown as typeof fetch);
		await s.put({ workspace: "default", prompt: { name: "x", body: "y", tags: ["t"] } });
		expect(calls[0].url).toBe("/api/workspaces/default/prompts");
		expect(calls[0].init.method).toBe("POST");
		expect(JSON.parse(calls[0].init.body as string)).toEqual({ name: "x", body: "y", tags: ["t"] });
	});

	it("AgentStore.put POSTs to the workspace agents endpoint", async () => {
		const calls: { url: string; init: RequestInit }[] = [];
		const fakeFetch = vi.fn(async (url: string, init?: RequestInit) => {
			calls.push({ url, init: init ?? {} });
			return { ok: true, json: async () => AGENTS[0] } as unknown as Response;
		});
		const { AgentStore } = await import("$lib/assets/AgentStore");
		const s = new AgentStore(fakeFetch as unknown as typeof fetch);
		await s.put({ workspace: "default", agent: { name: "agent-x", provider: "openai", model: "gpt-4o-mini" } });
		expect(calls[0].url).toBe("/api/workspaces/default/agents");
		expect(calls[0].init.method).toBe("POST");
	});
});
