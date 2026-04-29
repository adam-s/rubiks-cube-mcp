import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, fireEvent, cleanup, waitFor } from "@testing-library/svelte";
import VersionDetail from "$lib/components/prompts/VersionDetail.svelte";
import { ui } from "$lib/stores/ui.svelte";
import type { Prompt, RecentRun } from "$lib/api";

const PROMPT: Prompt = {
	id: "p1",
	name: "demo",
	head_version_id: "v2",
	versions: [
		{ id: "v1", name: "demo", body: "alpha\nfirst", variables: [], version: 1, parent_version_id: null, created_ns: 1 },
		{ id: "v2", name: "demo", body: "alpha\nsecond", variables: [], version: 2, parent_version_id: "v1", created_ns: 2 },
	],
};

const RUN_ON_V2: RecentRun = {
	run_id: "r1",
	session_id: "s",
	workspace: "ws",
	status: "solved",
	started_ns: 5,
	n_events: 0,
	meta: { prompt_id: "p1", prompt_version_id: "v2", model: "gpt" },
};

beforeEach(() => {
	ui.activePromptId = "p1";
	ui.activePromptVersionId = "v2";
	ui.compareBaseId = null;
	ui.vdTab = "body";
	ui.selectedWorkspaceId = "ws";
});
afterEach(() => {
	cleanup();
	vi.unstubAllGlobals();
});

describe("VersionDetail", () => {
	it("breadcrumb reads `<prompt> › v{n} (head)` when head is selected", () => {
		const { getByTestId } = render(VersionDetail, {
			props: { prompt: PROMPT, recentRuns: [], openEditor: false },
		});
		const head = getByTestId("vd-header") as HTMLElement;
		expect(head.textContent).toContain("demo");
		expect(head.textContent).toContain("v2 (head)");
	});

	it("keeps the detail header and tabs when no prompt is selected", () => {
		const { getByTestId, queryByTestId } = render(VersionDetail, {
			props: { prompt: null, recentRuns: [], openEditor: false },
		});
		const head = getByTestId("vd-header") as HTMLElement;
		expect(head.textContent).toContain("no prompt");
		expect(head.textContent).toContain("no version");
		expect(getByTestId("vd-tab-body")).toBeTruthy();
		expect(getByTestId("vd-tab-runs").textContent).toContain("(0)");
		// Diff tab is selection-driven (read-only). With no compare pair
		// it stays inactive — aria-disabled signals the visual dim state,
		// no `disabled` attribute since the element is no longer a button.
		expect(getByTestId("vd-tab-diff").getAttribute("aria-disabled")).toBe("true");
		expect(queryByTestId("vd-new-run")).toBeNull();
	});

	it("Body tab shows the selected version's body by default", () => {
		const { getByTestId } = render(VersionDetail, {
			props: { prompt: PROMPT, recentRuns: [], openEditor: false },
		});
		const body = getByTestId("vd-body");
		expect(body.textContent).toBe("alpha\nsecond");
	});

	it("Diff tab is enabled iff a base is armed against a different active; reverts to Body when the diff goes degenerate while showing", async () => {
		const { getByTestId, rerender } = render(VersionDetail, {
			props: { prompt: PROMPT, recentRuns: [], openEditor: false },
		});
		// No base → Body is the active tab; Diff is dimmed.
		expect(getByTestId("vd-tab-body").getAttribute("aria-selected")).toBe("true");
		expect(getByTestId("vd-tab-diff").getAttribute("aria-disabled")).toBe("true");

		// Arm base = v1 against active = v2. Diff is now ready. Tab
		// transitions are gesture-driven (a real diff-button click also
		// flips vdTab), so simulate that here too.
		ui.compareBaseId = "v1";
		ui.vdTab = "diff";
		await rerender({ prompt: PROMPT, recentRuns: [], openEditor: false });
		expect(getByTestId("vd-tab-diff").getAttribute("aria-selected")).toBe("true");
		expect(getByTestId("vd-tab-diff").getAttribute("aria-disabled")).toBe("false");

		// Diff goes degenerate (active === base). The cleanup effect bounces
		// vdTab to Body but leaves compareBaseId armed — moving active back
		// to a different version re-engages the diff without re-arming.
		ui.activePromptVersionId = "v1";
		await rerender({ prompt: PROMPT, recentRuns: [], openEditor: false });
		expect(getByTestId("vd-tab-body").getAttribute("aria-selected")).toBe("true");
		expect(getByTestId("vd-tab-diff").getAttribute("aria-disabled")).toBe("true");
		expect(ui.compareBaseId).toBe("v1"); // armed, just degenerate
	});

	it("Body and Runs tabs preserve compareBaseId — only the Diff tab renders the badges, but state survives the visit elsewhere", async () => {
		const { getByTestId } = render(VersionDetail, {
			props: { prompt: PROMPT, recentRuns: [], openEditor: false },
		});
		ui.compareBaseId = "v1";
		ui.vdTab = "diff";
		await fireEvent.click(getByTestId("vd-tab-body"));
		expect(ui.compareBaseId).toBe("v1"); // preserved
		expect(ui.vdTab).toBe("body");
		await fireEvent.click(getByTestId("vd-tab-runs"));
		expect(ui.compareBaseId).toBe("v1"); // still preserved
		expect(ui.vdTab).toBe("runs");
		// Diff tab is still enabled so the user can click back into the diff.
		expect(getByTestId("vd-tab-diff").getAttribute("aria-disabled")).toBe("false");
	});

	it("Runs tab counts and lists only runs whose meta.prompt_version_id matches", async () => {
		const { getByTestId } = render(VersionDetail, {
			props: { prompt: PROMPT, recentRuns: [RUN_ON_V2], openEditor: false },
		});
		// Tab badge reflects the count (1 for v2; 0 for v1).
		expect(getByTestId("vd-tab-runs").textContent).toContain("(1)");
		await fireEvent.click(getByTestId("vd-tab-runs"));
		const list = getByTestId("vd-runs");
		expect(list.querySelectorAll("[data-testid=\"vd-run-row\"]").length).toBe(1);
	});

	it("Save calls promptStore.put with current body+name; pin advances to the new head", async () => {
		const fetchSpy = vi.fn(async (url: string, init?: RequestInit) => {
			if (init?.method === "POST") {
				return {
					ok: true,
					json: async () => ({
						id: "p1", name: "demo", head_version_id: "v3",
						versions: [
							...PROMPT.versions,
							{ id: "v3", name: "demo", body: "alpha\nthird", variables: [], version: 3, parent_version_id: "v2", created_ns: 3 },
						],
					}),
				} as unknown as Response;
			}
			return { ok: true, json: async () => ({}) } as unknown as Response;
		});
		vi.stubGlobal("fetch", fetchSpy);

		const { getByTestId } = render(VersionDetail, {
			props: { prompt: PROMPT, recentRuns: [], openEditor: true },
		});
		// openEditor=true seeds the textarea with selected body.
		const ta = (await waitFor(() => getByTestId("vd-editor-textarea"))) as HTMLTextAreaElement;
		await fireEvent.input(ta, { target: { value: "alpha\nthird" } });
		await fireEvent.click(getByTestId("vd-editor-save"));

		await waitFor(() => expect(fetchSpy).toHaveBeenCalled());
		const postCall = fetchSpy.mock.calls.find(([, init]) => (init as RequestInit | undefined)?.method === "POST")!;
		const body = JSON.parse((postCall[1] as RequestInit).body as string);
		expect(body).toMatchObject({ id: "p1", name: "demo", body: "alpha\nthird" });
		await waitFor(() => expect(ui.activePromptVersionId).toBe("v3"));
	});
});
