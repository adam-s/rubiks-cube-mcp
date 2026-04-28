import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, fireEvent, cleanup } from "@testing-library/svelte";

afterEach(() => {
	cleanup();
	vi.unstubAllGlobals();
	try { localStorage.clear(); } catch { /* ignore */ }
});

import WorkspaceTree from "$lib/components/library/WorkspaceTree.svelte";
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
	ui.focused = null;
});

function stubFetch() {
	const fn = vi.fn(async (url: string) => {
		if (url.endsWith("/prompts")) return { ok: true, json: async () => PROMPTS } as unknown as Response;
		if (url.endsWith("/agents")) return { ok: true, json: async () => AGENTS } as unknown as Response;
		return { ok: true, json: async () => ({}) } as unknown as Response;
	});
	vi.stubGlobal("fetch", fn);
	return fn;
}

describe("WorkspaceTree", () => {
	it("renders two top-level branches with counts (Prompts, Agents)", async () => {
		stubFetch();
		const { findAllByTestId } = render(WorkspaceTree);
		const branches = await findAllByTestId("tree-branch");
		expect(branches.length).toBe(2);
		const labels = branches.map((b) => b.getAttribute("data-branch"));
		expect(labels).toEqual(["prompts", "agents"]);
	});

	it("loads prompts and agents on mount", async () => {
		stubFetch();
		const { findAllByTestId } = render(WorkspaceTree);
		const promptRows = await findAllByTestId("prompt-row");
		expect(promptRows.length).toBe(2);
		const agentRows = await findAllByTestId("agent-row");
		expect(agentRows.length).toBe(1);
	});

	it("clicking a prompt row sets ui.focused = {kind:'prompt', id}", async () => {
		stubFetch();
		const { findAllByTestId } = render(WorkspaceTree);
		const rows = await findAllByTestId("prompt-row");
		await fireEvent.click(rows[0]);
		expect(ui.focused).toEqual({ kind: "prompt", id: "p1" });
	});

	it("clicking an agent row sets ui.focused = {kind:'agent', id}", async () => {
		stubFetch();
		const { findAllByTestId } = render(WorkspaceTree);
		const rows = await findAllByTestId("agent-row");
		await fireEvent.click(rows[0]);
		expect(ui.focused).toEqual({ kind: "agent", id: "a1" });
	});

	it("collapsing a branch persists state to localStorage", async () => {
		stubFetch();
		const { findAllByTestId } = render(WorkspaceTree);
		const branches = await findAllByTestId("tree-branch");
		// Default: all branches expanded. Click the prompts header to collapse.
		await fireEvent.click(branches[0]);
		const raw = localStorage.getItem("rubiks-dash:tree.expanded");
		expect(raw).not.toBeNull();
		const v = JSON.parse(raw as string);
		expect(v.prompts).toBe(false);
		expect(v.agents).toBe(true);
	});

	it("shows an empty-state message when no workspace is selected", async () => {
		ui.selectedWorkspaceId = null;
		stubFetch();
		const { findByTestId, findAllByTestId } = render(WorkspaceTree);
		const root = await findByTestId("workspace-tree");
		expect(root.textContent).toContain("Pick a workspace");
		// Branches still render with empty counts; lists inside are empty.
		const branches = await findAllByTestId("tree-branch");
		expect(branches.length).toBe(2);
		expect(root.querySelectorAll("[data-testid='prompt-row']").length).toBe(0);
		expect(root.querySelectorAll("[data-testid='agent-row']").length).toBe(0);
	});
});

describe("PromptStore.put / AgentStore.put — workspace endpoints", () => {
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
