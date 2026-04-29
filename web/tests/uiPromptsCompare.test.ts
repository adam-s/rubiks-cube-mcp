import { describe, it, expect, beforeEach } from "vitest";
import { ui } from "$lib/stores/ui.svelte";

describe("ui.togglePromptsCompare", () => {
	beforeEach(() => {
		ui.promptsCompareIds = [null, null];
	});

	it("first pick fills slot a", () => {
		const next = ui.togglePromptsCompare("v1");
		expect(next).toEqual(["v1", null]);
		expect(ui.promptsCompareIds).toEqual(["v1", null]);
	});

	it("second pick fills slot b", () => {
		ui.togglePromptsCompare("v1");
		const next = ui.togglePromptsCompare("v2");
		expect(next).toEqual(["v1", "v2"]);
	});

	it("third pick drops the oldest (a) and shifts b → a", () => {
		ui.togglePromptsCompare("v1");
		ui.togglePromptsCompare("v2");
		const next = ui.togglePromptsCompare("v3");
		// v1 dropped, v2 takes slot a, v3 takes slot b — capped at 2.
		expect(next).toEqual(["v2", "v3"]);
	});

	it("re-picking a selected id de-selects it", () => {
		ui.togglePromptsCompare("v1");
		ui.togglePromptsCompare("v2");
		const next = ui.togglePromptsCompare("v1");
		expect(next).toEqual(["v2", null]);
	});

	it("clearing activePromptId resets the compare pair", () => {
		ui.togglePromptsCompare("v1");
		ui.togglePromptsCompare("v2");
		ui.activePromptId = "p-other"; // setter resets compareIds (a stale pair would be meaningless against another prompt)
		expect(ui.promptsCompareIds).toEqual([null, null]);
	});
});
