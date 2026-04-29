import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, fireEvent, cleanup } from "@testing-library/svelte";
import VersionList from "$lib/components/prompts/VersionList.svelte";
import { ui } from "$lib/stores/ui.svelte";
import type { Prompt } from "$lib/api";

const PROMPT: Prompt = {
	id: "p1",
	name: "demo",
	head_version_id: "v3",
	versions: [
		{ id: "v1", name: "demo", body: "first", variables: [], version: 1, parent_version_id: null, created_ns: 1, tags: [] },
		{ id: "v2", name: "demo", body: "second", variables: [], version: 2, parent_version_id: "v1", created_ns: 2, tags: [] },
		{ id: "v3", name: "demo", body: "third", variables: [], version: 3, parent_version_id: "v2", created_ns: 3, tags: [] },
	],
};

beforeEach(() => {
	ui.activePromptId = "p1";
	ui.activePromptVersionId = "v3";
	ui.promptsCompareIds = [null, null];
});
afterEach(() => cleanup());

describe("VersionList", () => {
	it("renders the prompt name + version count in the breadcrumb", () => {
		const onNewVersion = vi.fn();
		const { getByTestId } = render(VersionList, {
			props: { prompt: PROMPT, recentRuns: [], onNewVersion },
		});
		const head = getByTestId("version-list-header") as HTMLElement;
		expect(head.textContent).toContain("demo");
		expect(head.textContent).toContain("3 versions");
	});

	it("keeps the version pane scaffold when no prompt is selected", () => {
		const { getByTestId, queryByTestId } = render(VersionList, {
			props: { prompt: null, recentRuns: [] },
		});
		const head = getByTestId("version-list-header") as HTMLElement;
		expect(head.textContent).toContain("no prompt");
		expect(head.textContent).toContain("0 versions");
		expect(getByTestId("version-list-rows").textContent).toContain("Pick a prompt");
		expect(queryByTestId("version-list-new")).toBeNull();
	});

	it("marks the head version with '(head)'", () => {
		const onNewVersion = vi.fn();
		const { getAllByTestId } = render(VersionList, {
			props: { prompt: PROMPT, recentRuns: [], onNewVersion },
		});
		const rows = getAllByTestId("version-row");
		// First row is newest (v3 = head).
		expect(rows[0].textContent).toContain("v3 (head)");
		expect(rows[1].textContent).toContain("v2");
		expect(rows[1].textContent).not.toContain("(head)");
	});

	it("clicking a row toggles the compare pair and tracks active as the most-recent slot", async () => {
		const onNewVersion = vi.fn();
		const { getAllByTestId } = render(VersionList, {
			props: { prompt: PROMPT, recentRuns: [], onNewVersion },
		});
		const rows = getAllByTestId("version-row");
		// Click v1 → pair=[v1, null], active=v1.
		await fireEvent.click(rows[2]);
		expect(ui.promptsCompareIds).toEqual(["v1", null]);
		expect(ui.activePromptVersionId).toBe("v1");
	});

	it("row clicks drive ui.promptsCompareIds (FIFO, capped at 2)", async () => {
		const onNewVersion = vi.fn();
		const { getAllByTestId } = render(VersionList, {
			props: { prompt: PROMPT, recentRuns: [], onNewVersion },
		});
		const rows = getAllByTestId("version-row");
		// Pick v3, v2, then v1: expect [v2, v1] (oldest pick dropped).
		await fireEvent.click(rows[0]); // v3
		await fireEvent.click(rows[1]); // v2
		await fireEvent.click(rows[2]); // v1
		expect(ui.promptsCompareIds).toEqual(["v2", "v1"]);
		expect(ui.activePromptVersionId).toBe("v1");
	});

	it("'+ new version' button invokes onNewVersion (parent owns the editor)", async () => {
		const onNewVersion = vi.fn();
		const { getByTestId } = render(VersionList, {
			props: { prompt: PROMPT, recentRuns: [], onNewVersion },
		});
		await fireEvent.click(getByTestId("version-list-new"));
		expect(onNewVersion).toHaveBeenCalledOnce();
	});
});
