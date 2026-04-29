<script lang="ts">
	import CubeCanvas from "./CubeCanvas.svelte";
	import CubeNet from "./CubeNet.svelte";
	import type { RunEvent } from "$lib/api";
	import { SOLVED } from "$lib/cube";
	import { applyMove, parseMoveSeq, clampedAnimDurationMs, ANIM_DEFAULT_MS, type Move } from "$lib/cube3d";
	import { ui } from "$lib/stores/ui.svelte";
	import { log } from "$lib/debug";
	import { Tween } from "svelte/motion";
	import { cubicInOut } from "svelte/easing";
	import { onDestroy } from "svelte";

	interface Props {
		events: RunEvent[];
		ghost?: boolean;
	}
	let { events, ghost = false }: Props = $props();

	const facelet = $derived.by(() => {
		if (ghost) return SOLVED;
		const t = ui.currentT;
		let last: string | null = null;
		let toolCallSeen = 0;
		for (const e of events) {
			if (t !== null && e.ts_ns > t) break;
			if (e.kind === "tool_call") {
				toolCallSeen++;
				if (typeof e.result_state === "string" && e.result_state.length === 54) {
					last = e.result_state;
				}
			}
		}
		if (last) {
			log("CubePanel.facelet", "from tool_call.result_state", () => ({ eventsLen: events.length, toolCallSeen, ts_ns_lim: t, faceletEqualsSolved: last === SOLVED, faceletHead: last?.slice(0, 12) }));
			return last;
		}
		for (let i = events.length - 1; i >= 0; i--) {
			const e = events[i];
			if (t !== null && e.ts_ns > t) continue;
			if (typeof e.final_facelet === "string" && e.final_facelet.length === 54) {
				log("CubePanel.facelet", "from final_facelet", () => ({ eventsLen: events.length, toolCallSeen, ts_ns_lim: t, faceletEqualsSolved: e.final_facelet === SOLVED, faceletHead: (e.final_facelet as string).slice(0, 12) }));
				return e.final_facelet;
			}
		}
		log("CubePanel.facelet", "default SOLVED fallback", () => ({ eventsLen: events.length, toolCallSeen, ts_ns_lim: t }));
		return SOLVED;
	});

	// Map an end-of-run status to a status token. Lives outside the derived
	// to make the contract explicit: every endStatus we know maps to one
	// of --status-{ok,warn,error,cancel,live}; unknown statuses fall through
	// to text-secondary (a non-claim about success).
	function statusVar(endStatus: string): string {
		switch (endStatus) {
			case "solved":    return "var(--status-ok)";
			case "abandoned": return "var(--status-warn)";
			case "max_turns": return "var(--status-warn)";
			case "cancelled": return "var(--status-cancel)";
			case "error":     return "var(--status-error)";
			default:          return "var(--text-secondary)";
		}
	}

	// ── Animation orchestrator ────────────────────────────────────────
	// Tracks the index (in the playhead-filtered tool_call list) of the
	// most-recently-rendered tool_call. -1 means we have rendered none.
	// When the list grows by exactly one entry, animate. When it grows
	// by more (page-loading a saved run, scrubbing forward over many
	// tool_calls) or shrinks (scrubbing backward), snap.

	let displayFacelet = $state(SOLVED);
	let displayMove = $state<Move | null>(null);
	const progress = new Tween(0, { duration: 300, easing: cubicInOut });
	let lastShownIdx = -1;
	let animToken = 0;

	// Animation-duration policy lives in cube3d.ts as a pure function
	// (`clampedAnimDurationMs`) so the boundary cases are unit-testable.
	// We just look up the next tool_call's ts_ns here.

	function nextToolCallTsAfter(ts: number): number | null {
		for (const e of events) {
			if (e.kind === "tool_call" && e.ts_ns > ts) return e.ts_ns;
		}
		return null;
	}

	const toolCallsUpToT = $derived.by<RunEvent[]>(() => {
		if (ghost) return [];
		const t = ui.currentT;
		const out: RunEvent[] = [];
		for (const e of events) {
			if (e.kind !== "tool_call") continue;
			if (t !== null && e.ts_ns > t) break;
			out.push(e);
		}
		return out;
	});

	function getMovesFromToolCall(tc: RunEvent): { pre: string; moves: Move[] } | null {
		try {
			if (tc.tool === "scramble") {
				const sm = (tc.result as { scramble_moves?: unknown } | undefined)?.scramble_moves;
				if (typeof sm !== "string") return null;
				return { pre: SOLVED, moves: parseMoveSeq(sm) };
			}
			if (tc.tool === "apply_moves") {
				const a = tc.args as { moves?: unknown; facelet?: unknown } | undefined;
				if (!a || typeof a.moves !== "string" || typeof a.facelet !== "string") return null;
				if (a.facelet.length !== 54) return null;
				return { pre: a.facelet, moves: parseMoveSeq(a.moves) };
			}
		} catch {
			return null;
		}
		return null;
	}

	function snapTo(f: string): void {
		animToken++;
		displayFacelet = f;
		displayMove = null;
		// Snap cancels any in-flight queue, so the wall-clock guard releases.
		ui.cubeAnimating = false;
		void progress.set(0, { duration: 0 });
	}

	// Race a tween promise with a timeout safety-net. Without this, an
	// awaiter on `progress.set(1, { duration })` can hang forever when
	// `snapTo()` (or another concurrent `progress.set(0, { duration: 0 })`)
	// supersedes the in-flight tween — the older promise never settles, so
	// `animateOne` stays suspended and `animateSequence`'s `finally` never
	// runs. Discovered during a runtime review that observed orphaned
	// queues after run-switch mid-animation. The timeout caps the await at
	// `dur + TWEEN_GRACE_MS`; the next token check in animateOne then
	// short-circuits the cancelled path normally and the closure unwinds.
	const TWEEN_GRACE_MS = 50;
	function awaitTweenOrTimeout(p: Promise<unknown>, dur: number): Promise<void> {
		return new Promise<void>((resolve) => {
			let done = false;
			const finish = () => { if (!done) { done = true; resolve(); } };
			p.then(finish, finish);
			setTimeout(finish, dur + TWEEN_GRACE_MS);
		});
	}

	// Animate a single tool_call. Token is owned by the caller (`animateSequence`)
	// so a multi-tool_call queue uses one token across the whole queue and a
	// snap or scrub during the queue cancels every remaining iteration.
	async function animateOne(tc: RunEvent, myToken: number): Promise<void> {
		const info = getMovesFromToolCall(tc);
		const post = typeof tc.result_state === "string" && tc.result_state.length === 54 ? tc.result_state : null;
		if (!info || info.moves.length === 0) {
			if (myToken === animToken) {
				displayFacelet = post ?? facelet;
				displayMove = null;
				await progress.set(0, { duration: 0 });
			}
			return;
		}
		// Replay mode: every move animates at the full default per-move
		// duration regardless of playback speed. The wall-clock RAF is paused
		// while we run, so density doesn't matter — the timestrip waits.
		// Live mode: clampedAnimDurationMs decides whether to snap based on
		// how soon the next tool_call lands in playback time.
		let dur: number;
		if (ui.replayMode) {
			dur = ANIM_DEFAULT_MS;
		} else {
			const policy = clampedAnimDurationMs({
				thisTs: tc.ts_ns,
				nextTs: nextToolCallTsAfter(tc.ts_ns),
				moveCount: info.moves.length,
				playbackSpeed: ui.playbackSpeed,
			});
			if (policy.snap) {
				if (myToken === animToken) {
					displayFacelet = post ?? facelet;
					displayMove = null;
					await progress.set(0, { duration: 0 });
				}
				return;
			}
			dur = policy.durMs;
		}
		log("CubePanel.anim", "start", () => ({ tool: tc.tool, moves: info.moves, ts_ns: tc.ts_ns, dur, speed: ui.playbackSpeed, replay: ui.replayMode }));
		let state = info.pre;
		for (const m of info.moves) {
			if (myToken !== animToken) return;
			displayFacelet = state;
			displayMove = m;
			await progress.set(0, { duration: 0 });
			if (myToken !== animToken) return;
			// Wrap the long-duration tween — if it's superseded by a
			// concurrent progress.set(0,…) (snap, run switch, replay toggle)
			// the original promise can hang and never settle.
			await awaitTweenOrTimeout(progress.set(1, { duration: dur }), dur);
			if (myToken !== animToken) return;
			state = applyMove(state, m);
		}
		if (myToken !== animToken) return;
		// Snap to the authoritative post-state from the event (guards against
		// drift between client-side applyMove and the server) and clear the
		// tween.
		displayFacelet = post ?? state;
		displayMove = null;
		await progress.set(0, { duration: 0 });
		log("CubePanel.anim", "end", () => ({ ts_ns: tc.ts_ns }));
	}

	// Drive a queue of tool_calls under one cancellation token. Owns the
	// `cubeAnimating` flag — `true` for the whole queue lifetime, cleared on
	// completion or cancellation. The timestrip's RAF guard reads this flag
	// in replay mode to pause wall-clock advancement while we run.
	async function animateSequence(seq: RunEvent[]): Promise<void> {
		if (seq.length === 0) return;
		const myToken = ++animToken;
		ui.cubeAnimating = true;
		log("CubePanel.replay", "queue start", () => ({ count: seq.length, replay: ui.replayMode }));
		try {
			for (const tc of seq) {
				if (myToken !== animToken) return;
				await animateOne(tc, myToken);
			}
			log("CubePanel.replay", "queue end", () => ({ count: seq.length }));
		} finally {
			// Only clear if no newer animation has bumped the token. This
			// prevents a finishing queue from clobbering a subsequent
			// animation's cubeAnimating signal.
			if (myToken === animToken) ui.cubeAnimating = false;
		}
	}

	// Run-switch guard. When ui.selectedRunId changes, the events prop is
	// about to be replaced (or already was) with a different run's stream.
	// Reset the orchestrator's bookkeeping so the next $effect tick treats
	// the new events as a fresh start — without this, lastShownIdx points
	// at a tool_call index from the prior run and the comparison against
	// the new toolCallsUpToT.length is meaningless (could spuriously
	// classify the transition as a single-step animation or kick off a
	// replay queue against the new run mid-load).
	let lastSelectedRunId = ui.selectedRunId;
	$effect(() => {
		const rid = ui.selectedRunId;
		if (rid === lastSelectedRunId) return;
		lastSelectedRunId = rid;
		animToken++; // cancel any in-flight animation from the prior run
		ui.cubeAnimating = false;
		lastShownIdx = -1;
		displayMove = null;
		void progress.set(0, { duration: 0 });
	});

	// Replay-mode toggle cancels any in-flight queue. Without this,
	// toggling replay OFF mid-queue lets the TimeStrip RAF guard release
	// (replayMode is now false) while `cubeAnimating` is still true from
	// the queue still draining; currentT advances to the next tool_call
	// and the orchestrator starts a *second* sequence overlapping the
	// first. Cancelling here keeps the contract "one queue at a time."
	let lastReplayMode = ui.replayMode;
	$effect(() => {
		const rm = ui.replayMode;
		if (rm === lastReplayMode) return;
		lastReplayMode = rm;
		if (!ui.cubeAnimating) return; // nothing in flight
		animToken++;
		ui.cubeAnimating = false;
		displayMove = null;
		void progress.set(0, { duration: 0 });
		log("CubePanel.replay", "toggle cancelled in-flight queue", () => ({ replayMode: rm }));
	});

	onDestroy(() => {
		animToken++;
		ui.cubeAnimating = false;
		displayMove = null;
		void progress.set(0, { duration: 0 });
	});

	$effect(() => {
		if (ghost) {
			snapTo(SOLVED);
			lastShownIdx = -1;
			return;
		}
		const tcs = toolCallsUpToT;
		const idxLatest = tcs.length - 1; // -1 if empty
		if (idxLatest === lastShownIdx) return;

		if (idxLatest < 0) {
			snapTo(facelet);
			lastShownIdx = -1;
			return;
		}

		if (idxLatest === lastShownIdx + 1) {
			// One new tool_call since we last rendered — animate it. Fires
			// for the first tool_call too (lastShownIdx was -1).
			lastShownIdx = idxLatest;
			void animateSequence([tcs[idxLatest]]);
			return;
		}

		// Multi-step forward jump. The replay queue is only meaningful
		// during active playback — scrubbing or run-loading should snap
		// instantly. When `ui.playing` is true and replay mode is on,
		// drain every missing tool_call as a sequential queue so the user
		// sees each move; the wall-clock RAF guard pauses time while we
		// run, so no further tool_calls land mid-queue. Otherwise, snap.
		if (ui.replayMode && ui.playing && idxLatest > lastShownIdx) {
			const startIdx = lastShownIdx + 1;
			lastShownIdx = idxLatest;
			void animateSequence(tcs.slice(startIdx, idxLatest + 1));
			return;
		}

		// Initial mount with prior history, fast-forward over many
		// tool_calls (live mode or paused replay), or backward scrub —
		// snap to the playhead facelet without animating, then resume
		// single-step animation from here.
		snapTo(facelet);
		lastShownIdx = idxLatest;
	});

	const status = $derived.by<{ word: string; color: string }>(() => {
		if (ghost) return { word: "", color: "var(--text-muted)" };
		const runId = ui.selectedRunId;
		if (runId && ui.activeRuns.has(runId)) return { word: "live", color: "var(--status-live)" };
		let endStatus: string | null = null;
		for (let i = events.length - 1; i >= 0; i--) {
			const e = events[i];
			if (e.kind === "run_end" && typeof e.status === "string") { endStatus = e.status; break; }
		}
		// If the run ended, trust its status — don't conflate it with whatever
		// facelet the playhead happens to be on. (Earlier this fell through to
		// `facelet === SOLVED` when endStatus was unhandled, which made
		// max_turns runs falsely show "solved" at t=run_start.)
		if (endStatus) {
			return { word: endStatus.replace(/_/g, " "), color: statusVar(endStatus) };
		}
		if (facelet === SOLVED) return { word: "solved", color: "var(--status-ok)" };
		return { word: "scrambled", color: "var(--text-secondary)" };
	});
</script>

	<section class="cube-stage" data-testid="cube-panel" class:ghost>
		<span class="spine" aria-hidden="true"></span>
		<div class="viewport-bar" aria-hidden="true">
			<span>cube view</span>
			<span>{ghost ? "solved reference" : ""}</span>
		</div>
		<div class="split">
			<div class="pane pane-3d">
				<CubeCanvas
					facelet={displayFacelet}
					move={displayMove}
					rotationProgress={progress.current}
					showLabels
				/>
			</div>
			<div class="pane pane-net">
				<CubeNet facelet={displayFacelet} showLabels />
			</div>
		</div>
		{#if status.word}
			<div class="status" data-testid="cube-status" style:color={status.color}>{status.word}</div>
		{/if}
</section>

<style>
	.cube-stage {
		position: relative;
		display: flex;
		flex-direction: column;
		align-items: center;
			justify-content: center;
			gap: 6px;
			width: 100%;
			min-height: 0;
			flex: 1 1 auto;
			padding: 24px 0 4px;
			background:
				linear-gradient(var(--grid-minor) 1px, transparent 1px),
				linear-gradient(90deg, var(--grid-minor) 1px, transparent 1px),
				linear-gradient(var(--surface-1), var(--surface-1));
			background-size: var(--cube-grid-tile) var(--cube-grid-tile), var(--cube-grid-tile) var(--cube-grid-tile), 100% 100%;
			background-position: -1px -1px;
			overflow: hidden;
		}
		.spine {
			position: absolute;
			top: 0;
		left: 0;
		right: 0;
		height: 1px;
		background: var(--accent);
		opacity: var(--opacity-strong);
		}
		.cube-stage.ghost .spine { display: none; }
		.viewport-bar {
			position: absolute;
			top: 0;
			left: 0;
			right: 0;
			height: var(--chrome-viewport-bar);
			display: flex;
			align-items: center;
			justify-content: space-between;
			padding: 0 8px;
			background: var(--surface-2);
			border-bottom: 1px solid var(--border-soft);
			font-family: var(--font-mono);
			font-size: 11px;
			color: var(--text-secondary);
			text-transform: lowercase;
			letter-spacing: 0;
		}
		.viewport-bar > span:last-child { color: var(--text-muted); }
		.split {
			display: flex;
			flex-direction: row;
			align-items: stretch;
			justify-content: center;
			gap: 8px;
			min-height: 0;
			flex: 1 1 auto;
			width: 100%;
			padding: 0 8px;
		}
		.pane {
			flex: 1 1 0;
			min-width: 0;
			min-height: 0;
			display: flex;
			justify-content: center;
			align-items: center;
			position: relative;
		}
		.pane-net :global(svg) {
			display: block;
			height: 100%;
			max-height: 100%;
			width: auto;
			max-width: 100%;
		}
		.cube-stage.ghost .split { opacity: var(--opacity-faint); }
		.status {
			position: absolute;
			right: 8px;
			bottom: 8px;
			font-family: var(--font-mono);
			font-size: 11px;
			letter-spacing: 0.04em;
		text-transform: lowercase;
	}
</style>
