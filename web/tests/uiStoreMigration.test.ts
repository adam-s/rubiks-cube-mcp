import { describe, it, expect, beforeEach, vi } from "vitest";

describe("ui.svelte legacy project-key migration", () => {
	beforeEach(() => {
		vi.resetModules();
		// happy-dom provides a real localStorage. Just wipe it.
		try { localStorage.clear(); } catch { /* ignore */ }
	});

	it("removes rubiks-dash:filters.projects on module init", async () => {
		localStorage.setItem("rubiks-dash:filters.projects", JSON.stringify(["a", "b"]));
		localStorage.setItem("rubiks-dash:selectedProjectId", JSON.stringify("p1"));
		localStorage.setItem("rubiks-dash:theme", JSON.stringify("dark"));
		// Importing the module triggers the migration side-effect.
		await import("$lib/stores/ui.svelte");
		expect(localStorage.getItem("rubiks-dash:filters.projects")).toBeNull();
		expect(localStorage.getItem("rubiks-dash:selectedProjectId")).toBeNull();
		// Unrelated keys are preserved.
		expect(localStorage.getItem("rubiks-dash:theme")).toBe(JSON.stringify("dark"));
	});
});
