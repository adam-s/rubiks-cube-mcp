/**
 * RunInspector self-heals when the focused run doesn't exist in the
 * current workspace.
 *
 * Regression: a stale URL like
 *   /?workspace=funny&session=<OLD_DEFAULT>&run=<OLD_DEFAULT>
 * (written before the user switched to "funny", or hand-edited) was
 * hydrated into the store on page load. The inspector then issued
 *   GET /api/workspaces/funny/sessions/<OLD>/runs/<OLD>/summary
 * which 404'd, and the dashboard sat there showing the error forever
 * — the user had no way to know the URL was the cause.
 *
 * The fix recognizes 404 specifically (other errors keep showing) and
 * clears ui.focused. The +page.svelte $effect then rewrites the URL
 * without the stale session/run params, so a reload doesn't recur.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render } from "@testing-library/svelte";

import RunInspector from "$lib/components/inspector/RunInspector.svelte";
import { ui } from "$lib/stores/ui.svelte";

afterEach(() => {
	cleanup();
	vi.unstubAllGlobals();
});

describe("RunInspector self-heal", () => {
	beforeEach(() => {
		// Seed a focused run that points at a non-existent (workspace,
		// session, run) tuple — the URL-hydration regression shape.
		ui.focused = {
			kind: "run",
			id: "stale-run",
			session_id: "stale-sess",
			workspace: "funny",
		};
	});

	afterEach(() => {
		vi.useRealTimers();
	});

	it("clears ui.focused when the summary fetch 404s after retry budget", async () => {
		// RunInspector retries 4 times on 404 (100/200/400/800ms, total
		// ~1.5s) before clearing — that protects the wizard's "set focus
		// on launch" flow against the JSONL-flush race window. Drain the
		// retry chain with fake timers so the assertion catches the
		// post-retry state, not a mid-retry one.
		vi.useFakeTimers();
		vi.stubGlobal(
			"fetch",
			vi.fn(async () => ({
				ok: false,
				status: 404,
				text: async () =>
					JSON.stringify({ detail: "run not found: stale-run" }),
			})) as unknown as typeof fetch,
		);

		render(RunInspector, {
			props: {
				run_id: "stale-run",
				workspace: "funny",
				session_id: "stale-sess",
			},
		});

		// 100 + 200 + 400 + 800 = 1500ms of retry delays; advance past
		// that with a healthy margin so the final clear-focus branch
		// runs.
		await vi.advanceTimersByTimeAsync(2000);
		expect(ui.focused).toBeNull();
	});

	it("does NOT clear focus on non-404 errors (preserves observable error state)", async () => {
		vi.stubGlobal(
			"fetch",
			vi.fn(async () => ({
				ok: false,
				status: 500,
				text: async () => "internal error",
			})) as unknown as typeof fetch,
		);

		render(RunInspector, {
			props: {
				run_id: "stale-run",
				workspace: "funny",
				session_id: "stale-sess",
			},
		});

		// 500s skip the retry loop entirely (the production code only
		// retries on 404), so a small real-time wait is enough.
		await new Promise((r) => setTimeout(r, 20));
		// Backend hiccups (502, 500, 503) don't mean the run is gone —
		// clearing focus there would log the user out of their work
		// every time the dashboard had a transient blip.
		expect(ui.focused?.id).toBe("stale-run");
	});

	it("does NOT clear focus during the retry window (race against fresh launches)", async () => {
		// Regression for the wizard "set focus immediately, JSONL flushes
		// 100-500ms later" path. While retries are still in flight, the
		// inspector must hold focus — clearing too early would erase a
		// just-launched run before its first event hits disk.
		vi.useFakeTimers();
		vi.stubGlobal(
			"fetch",
			vi.fn(async () => ({
				ok: false,
				status: 404,
				text: async () =>
					JSON.stringify({ detail: "run not found: stale-run" }),
			})) as unknown as typeof fetch,
		);
		render(RunInspector, {
			props: {
				run_id: "stale-run",
				workspace: "funny",
				session_id: "stale-sess",
			},
		});
		// First retry delay is 100ms; advance to 50ms — still mid-retry.
		await vi.advanceTimersByTimeAsync(50);
		expect(ui.focused?.id).toBe("stale-run");
	});
});
