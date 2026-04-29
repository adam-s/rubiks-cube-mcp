import { describe, it, expect, beforeEach } from "vitest";
import { ui } from "$lib/stores/ui.svelte";

describe("ui.compareBaseId (single-base diff model)", () => {
	beforeEach(() => {
		ui.activePromptId = null;
		ui.activePromptVersionId = null;
		ui.compareBaseId = null;
	});

	it("starts unset (no diff in progress)", () => {
		expect(ui.compareBaseId).toBeNull();
	});

	it("setting compareBaseId arms the 'from' side; clearing disarms it", () => {
		ui.compareBaseId = "v1";
		expect(ui.compareBaseId).toBe("v1");
		ui.compareBaseId = null;
		expect(ui.compareBaseId).toBeNull();
	});

	it("compareBaseId and activePromptVersionId are independent — changing the active version does not touch the base", () => {
		ui.compareBaseId = "v3";
		ui.activePromptVersionId = "v5";
		expect(ui.compareBaseId).toBe("v3");
		ui.activePromptVersionId = "v6";
		expect(ui.compareBaseId).toBe("v3"); // still armed against the new active
	});

	it("switching activePromptId clears any armed compare base (a stale base is meaningless against a different prompt)", () => {
		ui.activePromptId = "p1";
		ui.compareBaseId = "v1";
		ui.activePromptId = "p2";
		expect(ui.compareBaseId).toBeNull();
	});
});
