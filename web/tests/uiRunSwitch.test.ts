/**
 * Run switching invalidates the prior run's playback state.
 *
 * Regression: clicking a different run while the timeline was playing kept
 * `ui.playing=true`, `ui.currentT` at a stale wall-clock value, and could
 * leave `ui.cubeAnimating` stuck true (if a tween was mid-flight). The
 * symptom users saw was "focused a different run, it just started play and
 * the timeline wasn't synced" — a combination of the carried-over playing
 * flag and the RAF loop's `lastFrame` jumping forward by a giant `dt` on
 * the first post-switch tick.
 *
 * The fix is `resetPlaybackOnRunSwitch()` invoked from every run-switch
 * entry point: the selectedRunId setter, the focused setter (when run
 * identity changes), and the workspace setter. This test pins the contract
 * so a refactor that drops one of those call sites fails loudly.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

describe("ui run switch — playback state reset", () => {
	beforeEach(() => {
		vi.resetModules();
		try { localStorage.clear(); } catch { /* ignore */ }
	});
	afterEach(() => {
		try { localStorage.clear(); } catch { /* ignore */ }
	});

	it("switching to a different run via selectedRunId resets currentT, playing, cubeAnimating", async () => {
		const { ui } = await import("$lib/stores/ui.svelte");

		ui.selectedRunId = "run-a";
		ui.currentT = 1_500_000_000;
		ui.playing = true;
		ui.cubeAnimating = true;
		ui.selectedEventId = "evt-stale";

		ui.selectedRunId = "run-b";

		expect(ui.selectedRunId).toBe("run-b");
		expect(ui.currentT).toBeNull();
		expect(ui.playing).toBe(false);
		expect(ui.cubeAnimating).toBe(false);
		expect(ui.selectedEventId).toBeNull();
	});

	it("re-setting the same run is a no-op (does NOT reset)", async () => {
		const { ui } = await import("$lib/stores/ui.svelte");

		ui.selectedRunId = "run-keep";
		ui.currentT = 1_500_000_000;
		ui.playing = true;

		ui.selectedRunId = "run-keep";

		expect(ui.currentT).toBe(1_500_000_000);
		expect(ui.playing).toBe(true);
	});

	it("clicking a different run via the focused setter (RunRow path) resets playback", async () => {
		const { ui } = await import("$lib/stores/ui.svelte");

		// Seed: focused on run-a with active playback.
		ui.focused = { kind: "run", id: "run-a", session_id: "sess", workspace: "default" };
		ui.currentT = 2_500_000_000;
		ui.playing = true;
		ui.cubeAnimating = true;

		// User clicks a different run. RunRow goes through the focused setter
		// (which writes selectedRunId via the closure var, not the setter), so
		// the reset must live in the focused setter as well.
		ui.focused = { kind: "run", id: "run-b", session_id: "sess", workspace: "default" };

		expect(ui.selectedRunId).toBe("run-b");
		expect(ui.currentT).toBeNull();
		expect(ui.playing).toBe(false);
		expect(ui.cubeAnimating).toBe(false);
	});

	it("focusing an event within the SAME run does NOT reset playback", async () => {
		const { ui } = await import("$lib/stores/ui.svelte");

		ui.focused = { kind: "run", id: "run-a", session_id: "sess", workspace: "default" };
		ui.currentT = 2_500_000_000;
		ui.playing = true;

		// Event focus inside the same run — playback should continue.
		ui.focused = { kind: "event", id: "evt-1" };

		expect(ui.selectedRunId).toBe("run-a");
		expect(ui.currentT).toBe(2_500_000_000);
		expect(ui.playing).toBe(true);
	});

	it("switching workspaces also resets playback (delegates to the same helper)", async () => {
		const { ui } = await import("$lib/stores/ui.svelte");

		ui.focused = { kind: "run", id: "run-a", session_id: "sess", workspace: "default" };
		ui.currentT = 1_000_000_000;
		ui.playing = true;
		ui.cubeAnimating = true;

		ui.selectedWorkspaceId = "other";

		expect(ui.currentT).toBeNull();
		expect(ui.playing).toBe(false);
		expect(ui.cubeAnimating).toBe(false);
	});
});
