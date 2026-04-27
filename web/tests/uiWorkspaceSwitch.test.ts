/**
 * Workspace switching invalidates focus + run/session selection.
 *
 * Regression: clicking "+ New workspace" → creating "funny" left
 * `ui.focused` pointing at the previous workspace's run, and the
 * inspector then issued
 *   GET /api/workspaces/funny/sessions/<OLD_SID>/runs/<OLD_RID>/summary
 * which 404'd. Same shape happens when a user just picks a different
 * workspace from the dropdown — the bug lives in the central setter.
 *
 * The fix is in ui.selectedWorkspaceId's setter: a real change clears
 * dependent state. This test pins the contract so a future cleanup
 * that "simplifies" the setter back to a bare assignment fails loudly.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

describe("ui.selectedWorkspaceId switch", () => {
	beforeEach(() => {
		vi.resetModules();
		try { localStorage.clear(); } catch { /* ignore */ }
	});
	afterEach(() => {
		try { localStorage.clear(); } catch { /* ignore */ }
	});

	it("clears focused run/session/event when switching to a different workspace", async () => {
		const { ui } = await import("$lib/stores/ui.svelte");

		// Seed via the focused setter — this is the realistic path: a user
		// clicks a run, which sets focused with workspace+session+id.
		ui.focused = {
			kind: "run",
			id: "run-old",
			session_id: "sess-old",
			workspace: "default",
		};
		expect(ui.selectedWorkspaceId).toBe("default");
		expect(ui.selectedRunId).toBe("run-old");
		expect(ui.selectedSessionId).toBe("sess-old");
		expect(ui.focused?.kind).toBe("run");

		// Switch workspaces.
		ui.selectedWorkspaceId = "funny";

		// All run/session/event/focus state must be cleared. Pre-fix it
		// stayed set, and a downstream fetch composed the new workspace
		// id with the old run id and 404'd.
		expect(ui.selectedWorkspaceId).toBe("funny");
		expect(ui.selectedRunId).toBeNull();
		expect(ui.selectedSessionId).toBeNull();
		expect(ui.selectedEventId).toBeNull();
		expect(ui.focused).toBeNull();
	});

	it("re-setting the same workspace is a no-op (does NOT clear)", async () => {
		const { ui } = await import("$lib/stores/ui.svelte");

		ui.focused = {
			kind: "run",
			id: "run-keep",
			session_id: "sess-keep",
			workspace: "default",
		};
		// Setting the SAME workspace must not clobber state — otherwise a
		// stray re-set in a $effect would silently drop the user's focus.
		ui.selectedWorkspaceId = "default";
		expect(ui.selectedRunId).toBe("run-keep");
		expect(ui.selectedSessionId).toBe("sess-keep");
		expect(ui.focused?.kind).toBe("run");
	});

	it("focused setter still cascades workspace through without nuking itself", async () => {
		const { ui } = await import("$lib/stores/ui.svelte");

		// Start in workspace B with no focus.
		ui.selectedWorkspaceId = "b";
		expect(ui.focused).toBeNull();

		// Now click a run that belongs to workspace A. The focused setter
		// writes selectedWorkspaceId via the closure var (NOT via the
		// public setter), so the clear-on-change logic must not fire and
		// drop the focus we're trying to set.
		ui.focused = {
			kind: "run",
			id: "run-a",
			session_id: "sess-a",
			workspace: "a",
		};
		expect(ui.selectedWorkspaceId).toBe("a");
		expect(ui.selectedRunId).toBe("run-a");
		expect(ui.focused?.id).toBe("run-a");
	});
});
