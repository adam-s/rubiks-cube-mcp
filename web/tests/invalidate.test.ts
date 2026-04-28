import { describe, it, expect } from "vitest";
import { invalidate } from "$lib/stores/invalidate.svelte";

describe("invalidate", () => {
	it("workspaces counter increments on bump", () => {
		const before = invalidate.workspaces.value;
		invalidate.workspaces.bump();
		expect(invalidate.workspaces.value).toBe(before + 1);
	});

	it("keyed counter is per-key isolated", () => {
		const beforeA = invalidate.prompts.get("ws-a");
		const beforeB = invalidate.prompts.get("ws-b");
		invalidate.prompts.bump("ws-a");
		expect(invalidate.prompts.get("ws-a")).toBe(beforeA + 1);
		expect(invalidate.prompts.get("ws-b")).toBe(beforeB);
	});

	it("bumpAll re-fires every keyed subscriber", () => {
		const ws1 = invalidate.runs.get("alpha");
		const ws2 = invalidate.runs.get("beta");
		invalidate.runs.bumpAll();
		expect(invalidate.runs.get("alpha")).toBeGreaterThan(ws1);
		expect(invalidate.runs.get("beta")).toBeGreaterThan(ws2);
	});

	it("invalidate.all() bumps every counter", () => {
		const wsBefore = invalidate.workspaces.value;
		const promptsBefore = invalidate.prompts.get("x");
		const runsBefore = invalidate.runs.get("x");
		const agentsBefore = invalidate.agents.get("x");
		const notesBefore = invalidate.notes.get("r1");
		invalidate.all();
		expect(invalidate.workspaces.value).toBe(wsBefore + 1);
		expect(invalidate.prompts.get("x")).toBeGreaterThan(promptsBefore);
		expect(invalidate.runs.get("x")).toBeGreaterThan(runsBefore);
		expect(invalidate.agents.get("x")).toBeGreaterThan(agentsBefore);
		expect(invalidate.notes.get("r1")).toBeGreaterThan(notesBefore);
	});
});
