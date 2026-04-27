/**
 * Workspace switcher failure path. Pre-fix, `loadList()` swallowed the
 * fetch error and `listLoaded` stayed false forever, so the menu was
 * stuck on "loading…" with no retry, no log line, and no way for the
 * user to know what happened.
 *
 * The unit test simulates the backend being unreachable by stubbing
 * WorkspaceStore.list to reject, and asserts the menu renders the
 * failed state (with a retry control). This is the layer of test
 * coverage that the codebase didn't have before — vitest fetch stubs
 * were always success-path, so a "loading…" forever bug could ship.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render } from "@testing-library/svelte";

import TopBar from "$lib/components/topbar/TopBar.svelte";
import { workspaceStore } from "$lib/assets/WorkspaceStore";

afterEach(() => {
	cleanup();
	vi.restoreAllMocks();
});

const PROPS = {
	events: [],
	status: "live" as const,
};

describe("TopBar workspace menu", () => {
	it("shows the failed state with retry when the backend is unreachable", async () => {
		const spy = vi
			.spyOn(workspaceStore, "list")
			.mockRejectedValue(new TypeError("Failed to fetch"));

		const { findByTestId, queryByTestId } = render(TopBar, { props: PROPS });

		// Open the menu — `loadList` fires on mount AND on toggle, so the
		// failed branch must render after the first fetch rejects.
		const disclosure = await findByTestId("workspace-disclosure");
		await fireEvent.click(disclosure);

		const failed = await findByTestId("workspace-failed");
		expect(failed.textContent).toContain("couldn't reach backend");
		expect(failed.textContent).toContain("Failed to fetch");
		expect(queryByTestId("workspace-loading")).toBeNull();

		// Retry must re-fire the request — the symptom we're guarding
		// against is the menu being permanently wedged. Clicking retry
		// without re-issuing the fetch would still meet the "shows an
		// error state" bar but leave the user no way out. Snapshot the
		// call count first; mount + reload-effect + toggle each call
		// list() once, so an absolute count would be brittle.
		const beforeRetry = spy.mock.calls.length;
		const retry = await findByTestId("workspace-retry");
		await fireEvent.click(retry);
		expect(spy.mock.calls.length).toBe(beforeRetry + 1);
	});

	it("transitions out of loading once the list resolves", async () => {
		vi.spyOn(workspaceStore, "list").mockResolvedValue([
			{
				id: "default",
				name: "default",
				description: "",
				default_provider: null,
				default_model: null,
				default_tool_set: null,
				tags: [],
				created_ns: 0,
			},
		]);

		const { findByTestId, queryByTestId } = render(TopBar, { props: PROPS });
		await fireEvent.click(await findByTestId("workspace-disclosure"));
		expect(await findByTestId("workspace-item-default")).toBeTruthy();
		expect(queryByTestId("workspace-loading")).toBeNull();
		expect(queryByTestId("workspace-failed")).toBeNull();
	});
});
