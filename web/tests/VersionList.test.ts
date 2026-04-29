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
		{ id: "v1", name: "demo", body: "first", variables: [], version: 1, parent_version_id: null, created_ns: 1 },
		{ id: "v2", name: "demo", body: "second", variables: [], version: 2, parent_version_id: "v1", created_ns: 2 },
		{ id: "v3", name: "demo", body: "third", variables: [], version: 3, parent_version_id: "v2", created_ns: 3 },
	],
};

beforeEach(() => {
	ui.activePromptId = "p1";
	ui.activePromptVersionId = "v3"; // head, the default-active that PromptsView would set
	ui.compareBaseId = null;
	ui.vdTab = "body";
});
afterEach(() => cleanup());

// Look up a row's compare button by version id. Positional indexing into
// `getAllByTestId(...)` is fragile because `cmp:disabled` is invisible
// (opacity 0) and the active row's button is intentionally hidden, so the
// number of "visible" buttons varies with state.
function cmpFor(vid: string): HTMLElement {
	const row = document.querySelector(`[data-version-id="${vid}"]`);
	if (!row) throw new Error(`row for ${vid} not found`);
	const btn = row.querySelector('[data-testid="version-row-compare"]') as HTMLElement | null;
	if (!btn) throw new Error(`compare button for ${vid} not rendered`);
	return btn;
}

describe("VersionList — unified diff model (compareBaseId ⇄ activePromptVersionId)", () => {
	it("renders the prompt name + version count in the breadcrumb", () => {
		const { getByTestId } = render(VersionList, {
			props: { prompt: PROMPT, recentRuns: [], onNewVersion: vi.fn() },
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

	it("marks the head version with a 'head' badge alongside the version id", () => {
		const { getAllByTestId } = render(VersionList, {
			props: { prompt: PROMPT, recentRuns: [], onNewVersion: vi.fn() },
		});
		const rows = getAllByTestId("version-row");
		// "head" pill is now rendered by the shared Pill primitive
		// (.pill); only the head row carries one with that text.
		expect(rows[0].textContent).toContain("v3");
		const headPill = Array.from(rows[0].querySelectorAll(".pill")).find(
			(el) => el.textContent === "head",
		);
		expect(headPill).toBeDefined();
		expect(rows[0].getAttribute("data-version-role")).toBe("head");
		expect(rows[1].textContent).not.toContain("head");
		expect(rows[1].getAttribute("data-version-role")).toBe("version");
	});

	it("clicking the row body sets active and never touches the compare base", async () => {
		const { getAllByTestId } = render(VersionList, {
			props: { prompt: PROMPT, recentRuns: [], onNewVersion: vi.fn() },
		});
		const rows = getAllByTestId("version-row");
		const viewButtons = getAllByTestId("version-row-view");
		// rows[2] = v1.
		await fireEvent.click(viewButtons[2]);
		expect(ui.activePromptVersionId).toBe("v1");
		expect(ui.compareBaseId).toBeNull();
		expect(rows[2].getAttribute("data-active")).toBe("true");
		expect(rows[2].getAttribute("data-compare")).toBe("idle");
	});

	it("clicking 'diff' on a non-active row arms it as base, switches vdTab to 'diff', and assigns chronological roles", async () => {
		const { getAllByTestId } = render(VersionList, {
			props: { prompt: PROMPT, recentRuns: [], onNewVersion: vi.fn() },
		});
		const rows = getAllByTestId("version-row");
		// Default active is v3 (head, set in beforeEach). Click v1's diff
		// button → base = v1, active stays v3. Diff = v1 → v3 (older first).
		await fireEvent.click(cmpFor("v1"));
		expect(ui.compareBaseId).toBe("v1");
		expect(ui.activePromptVersionId).toBe("v3"); // unchanged
		expect(ui.vdTab).toBe("diff");
		// rows[0] = v3 (head, also active = "to"); rows[2] = v1 (base = "from").
		expect(rows[0].getAttribute("data-compare")).toBe("to");
		expect(rows[2].getAttribute("data-compare")).toBe("from");
	});

	it("after arming a base, clicking another row's body updates the diff live (no out-of-sync)", async () => {
		const { getAllByTestId } = render(VersionList, {
			props: { prompt: PROMPT, recentRuns: [], onNewVersion: vi.fn() },
		});
		const rows = getAllByTestId("version-row");
		const viewButtons = getAllByTestId("version-row-view");
		// Arm base = v1.
		await fireEvent.click(cmpFor("v1"));
		expect(ui.compareBaseId).toBe("v1");
		// Now click v2's body → active = v2. Base stays v1. Diff = v1 → v2.
		await fireEvent.click(viewButtons[1]);
		expect(ui.compareBaseId).toBe("v1"); // base persists across active changes
		expect(ui.activePromptVersionId).toBe("v2");
		// rows[1] = v2 (active = "to"), rows[2] = v1 (base = "from").
		expect(rows[1].getAttribute("data-compare")).toBe("to");
		expect(rows[1].getAttribute("data-active")).toBe("true");
		expect(rows[2].getAttribute("data-compare")).toBe("from");
	});

	it("clicking the armed base's diff button again disarms and reverts vdTab to body", async () => {
		render(VersionList, {
			props: { prompt: PROMPT, recentRuns: [], onNewVersion: vi.fn() },
		});
		await fireEvent.click(cmpFor("v1"));
		expect(ui.compareBaseId).toBe("v1");
		expect(ui.vdTab).toBe("diff");
		await fireEvent.click(cmpFor("v1"));
		expect(ui.compareBaseId).toBeNull();
		expect(ui.vdTab).toBe("body");
	});

	it("clicking the body of the armed base leaves base armed and renders 'base-only' while still on the diff tab (the VersionDetail auto-bounce to Body is covered separately)", async () => {
		const { getAllByTestId } = render(VersionList, {
			props: { prompt: PROMPT, recentRuns: [], onNewVersion: vi.fn() },
		});
		const rows = getAllByTestId("version-row");
		const viewButtons = getAllByTestId("version-row-view");
		// Arm base = v1 (vdTab → diff). Then click v1's body → active = v1.
		await fireEvent.click(cmpFor("v1"));
		await fireEvent.click(viewButtons[2]);
		expect(ui.compareBaseId).toBe("v1");
		expect(ui.activePromptVersionId).toBe("v1");
		// VersionList in isolation: vdTab is still "diff" (no VersionDetail
		// is mounted to run the bounce-on-degenerate effect). The role
		// degrades gracefully to "base-only" so the user still sees their
		// pick at the moment they click.
		expect(rows[2].getAttribute("data-compare")).toBe("base-only");
	});

	it("badges are suppressed when vdTab !== 'diff' even though compareBaseId is still armed", async () => {
		const { getAllByTestId } = render(VersionList, {
			props: { prompt: PROMPT, recentRuns: [], onNewVersion: vi.fn() },
		});
		const rows = getAllByTestId("version-row");
		// Arm base = v1; vdTab → diff. Confirm role colors are live.
		await fireEvent.click(cmpFor("v1"));
		expect(rows[0].getAttribute("data-compare")).toBe("to");   // v3 (newer)
		expect(rows[2].getAttribute("data-compare")).toBe("from"); // v1 (older)
		// Now simulate the user clicking the Body tab. compareBaseId stays
		// armed; the role function should report idle for every row so no
		// red/green badges leak into the body view.
		ui.vdTab = "body";
		await fireEvent.click(getAllByTestId("version-row-view")[1]); // poke a render
		expect(ui.compareBaseId).toBe("v1");
		for (const row of rows) {
			expect(row.getAttribute("data-compare")).toBe("idle");
		}
	});

	it("the diff button on the active row is disabled (you can't compare a version against itself)", () => {
		render(VersionList, {
			props: { prompt: PROMPT, recentRuns: [], onNewVersion: vi.fn() },
		});
		// Default active = v3 (head). Its compare button should be disabled.
		const headBtn = cmpFor("v3");
		expect((headBtn as HTMLButtonElement).disabled).toBe(true);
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
