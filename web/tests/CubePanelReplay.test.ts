import { describe, it, expect, beforeEach, afterEach } from "vitest";
import { render, fireEvent, cleanup, waitFor } from "@testing-library/svelte";

afterEach(() => {
	cleanup();
	try { localStorage.clear(); } catch { /* ignore */ }
});

import CubePanel from "$lib/components/cube/CubePanel.svelte";
import TimeStripHeader from "$lib/components/timestrip/TimeStripHeader.svelte";
import { ui } from "$lib/stores/ui.svelte";
import { SOLVED } from "$lib/cube";

const T0 = 1_000_000_000_000;
// One scramble + four single-move tool_calls. Each tool_call has a result_state
// (54-char facelet) so the orchestrator's `post` lookup succeeds. The actual
// post-state values aren't important for these tests — the orchestrator only
// checks length===54 and the test asserts on lifecycle flags, not pixels.
const FAKE_FACELET = "U".repeat(9) + "R".repeat(9) + "F".repeat(9) + "D".repeat(9) + "L".repeat(9) + "B".repeat(9);
const events = [
	{ ts_ns: T0, kind: "run_start" },
	{ ts_ns: T0 + 1_000_000, kind: "tool_call", tool: "apply_moves", args: { moves: "U", facelet: SOLVED }, result_state: FAKE_FACELET },
	{ ts_ns: T0 + 2_000_000, kind: "tool_call", tool: "apply_moves", args: { moves: "R", facelet: FAKE_FACELET }, result_state: FAKE_FACELET },
	{ ts_ns: T0 + 3_000_000, kind: "tool_call", tool: "apply_moves", args: { moves: "F", facelet: FAKE_FACELET }, result_state: FAKE_FACELET },
	{ ts_ns: T0 + 4_000_000, kind: "tool_call", tool: "apply_moves", args: { moves: "D", facelet: FAKE_FACELET }, result_state: FAKE_FACELET },
	{ ts_ns: T0 + 10_000_000_000, kind: "run_end", status: "ended" },
];

beforeEach(() => {
	// Park the playhead BEFORE all events so toolCallsUpToT starts empty.
	// `null` would mean "no playhead set" — which the derivation interprets
	// as "show every event," giving a non-empty initial state and turning
	// scrub-forward tests into multi-step backward jumps. Starting before
	// run_start gives the orchestrator an empty initial mount.
	ui.currentT = T0 - 1_000_000;
	ui.playing = false;
	ui.replayMode = false;
	ui.cubeAnimating = false;
	ui.playbackSpeed = 1;
});

describe("ui.replayMode persistence", () => {
	it("writes to localStorage on assignment", () => {
		ui.replayMode = true;
		expect(localStorage.getItem("rubiks-dash:replayMode")).toBe("true");
		ui.replayMode = false;
		expect(localStorage.getItem("rubiks-dash:replayMode")).toBe("false");
	});

	it("setting cubeAnimating does NOT touch localStorage (transient)", () => {
		const before = localStorage.getItem("rubiks-dash:cubeAnimating");
		ui.cubeAnimating = true;
		ui.cubeAnimating = false;
		const after = localStorage.getItem("rubiks-dash:cubeAnimating");
		expect(before).toBeNull();
		expect(after).toBeNull();
	});
});

describe("TimeStripHeader replay toggle", () => {
	it("renders the replay button next to the speed selector", () => {
		const { getByTestId } = render(TimeStripHeader, { props: { events } });
		expect(getByTestId("tr-replay")).toBeTruthy();
	});

	it("clicking the button toggles ui.replayMode and reflects aria-pressed", async () => {
		const { getByTestId } = render(TimeStripHeader, { props: { events } });
		const btn = getByTestId("tr-replay");
		expect(ui.replayMode).toBe(false);
		expect(btn.getAttribute("aria-pressed")).toBe("false");
		await fireEvent.click(btn);
		expect(ui.replayMode).toBe(true);
		expect(btn.getAttribute("aria-pressed")).toBe("true");
		await fireEvent.click(btn);
		expect(ui.replayMode).toBe(false);
	});
});

describe("CubePanel orchestrator — replay vs live", () => {
	it("in replay mode, cubeAnimating becomes true when a tool_call enters the playhead window", async () => {
		ui.replayMode = true;
		render(CubePanel, { props: { events } });
		// Move the playhead past the first tool_call. The $effect should
		// notice idxLatest grew from -1 to 0 and call animateSequence,
		// which sets cubeAnimating=true synchronously before any await.
		ui.currentT = T0 + 1_500_000;
		await waitFor(() => expect(ui.cubeAnimating).toBe(true));
	});

	it("in live mode with dense moves, snap fires and cubeAnimating stays false", async () => {
		ui.replayMode = false;
		// Dense events: tool_calls 1ms apart. clampedAnimDurationMs sees the
		// cramped window and returns snap=true, so animateOne short-circuits
		// without ever flipping cubeAnimating to true via the queue path.
		// (The queue itself sets cubeAnimating=true — but for a single tool_call
		// in live mode that snaps, the user-facing observation is that the
		// flag clears immediately since the snap path bypasses tweens.)
		render(CubePanel, { props: { events } });
		ui.currentT = T0 + 5_000_000;
		// Wait briefly to let the orchestrator settle. In live mode with all
		// four tool_calls already past the playhead, the multi-step jump path
		// is taken: snap. cubeAnimating should NOT remain stuck at true.
		await new Promise((r) => setTimeout(r, 50));
		expect(ui.cubeAnimating).toBe(false);
	});

	it("in replay mode + playing, multi-step forward jump engages the queue", async () => {
		ui.replayMode = true;
		ui.playing = true; // queue path requires active playback
		render(CubePanel, { props: { events } });
		// Jump past all four tool_calls. Replay+playing path: queue all four
		// and drain sequentially. cubeAnimating stays true throughout.
		ui.currentT = T0 + 5_000_000;
		await waitFor(() => expect(ui.cubeAnimating).toBe(true), { timeout: 200 });
		// We don't wait for the full drain (4 × 300ms tweens = ~1.2s — too slow
		// for a unit test). The signal at start is enough to verify the queue
		// path is taken; the visual probe verifies end-to-end.
	});

	it("in replay mode but NOT playing, multi-step jump snaps (scrubbing is instant)", async () => {
		ui.replayMode = true;
		ui.playing = false; // scrubbing in replay mode should snap, not queue
		render(CubePanel, { props: { events } });
		ui.currentT = T0 + 5_000_000;
		await new Promise((r) => setTimeout(r, 50));
		expect(ui.cubeAnimating).toBe(false);
	});

	it("backward scrub snaps even mid-queue in replay mode", async () => {
		ui.replayMode = true;
		ui.playing = true;
		render(CubePanel, { props: { events } });
		// Forward across multiple tool_calls → queue starts.
		ui.currentT = T0 + 3_500_000;
		await waitFor(() => expect(ui.cubeAnimating).toBe(true), { timeout: 200 });
		// Backward scrub → snap path; snapTo() sets cubeAnimating=false.
		ui.currentT = T0 + 1_500_000;
		await waitFor(() => expect(ui.cubeAnimating).toBe(false), { timeout: 200 });
	});

	it("toggling replay OFF mid-queue cancels the in-flight queue immediately", async () => {
		ui.replayMode = true;
		ui.playing = true;
		render(CubePanel, { props: { events } });
		ui.currentT = T0 + 3_500_000;
		await waitFor(() => expect(ui.cubeAnimating).toBe(true), { timeout: 200 });
		// Toggle replay off — the queue should cancel immediately so the
		// RAF guard doesn't release with cubeAnimating still true and start
		// a second overlapping sequence.
		ui.replayMode = false;
		await waitFor(() => expect(ui.cubeAnimating).toBe(false), { timeout: 200 });
	});

	it("animateOne unwinds even when the tween promise is superseded (no orphaned closures)", async () => {
		// Regression: a runtime review observed `animateSequence` orphaned
		// (no `queue end` log, no `finally` reaching) when `progress.set(1)`
		// was awaited and a concurrent `progress.set(0,{duration:0})` from
		// snapTo was called — the older tween promise never settled. The
		// fix wraps the long-duration set in awaitTweenOrTimeout, capping
		// the wait at dur+50ms regardless of whether the tween settles.
		// This test exercises the path: start a queue, immediately snap,
		// confirm cubeAnimating drops to false within the cap window.
		ui.replayMode = true;
		ui.playing = true;
		render(CubePanel, { props: { events } });
		ui.currentT = T0 + 1_500_000; // queue starts (single-step path)
		await waitFor(() => expect(ui.cubeAnimating).toBe(true), { timeout: 200 });
		// Backward scrub triggers snapTo → animToken bump → in-flight tween
		// awaiter must unwind via the timeout path.
		ui.currentT = T0 - 500_000;
		// 300ms (default tween) + 50ms grace + buffer.
		await waitFor(() => expect(ui.cubeAnimating).toBe(false), { timeout: 500 });
	});
});
