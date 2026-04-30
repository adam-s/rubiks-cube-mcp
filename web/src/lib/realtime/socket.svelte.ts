import {
	wsWorkspaceUrl,
	wsUiUrl,
	wsUrl,
	type ActiveLoopMeta,
	type ActiveRunMeta,
	type RealtimeMessage,
	type RecentRun,
	type RunEvent,
} from "$lib/api";
import { evolutionStore } from "$lib/assets/EvolutionStore";
import { runStore } from "$lib/assets/RunStore";
import { invalidate } from "$lib/stores/invalidate.svelte";
import { ui, type LoopMeta } from "$lib/stores/ui.svelte";
import { applyUiCommand, type UiCommand } from "$lib/realtime/uiCommands";

export type SocketStatus = "idle" | "connecting" | "live" | "reconnecting" | "closed";

export type RunStatus = "running" | "ended" | "cancelled";

export interface SessionSocket {
	readonly events: RunEvent[];
	readonly status: SocketStatus;
	// Phase 8: incremental projections so consumers don't re-walk the
	// entire `events` array on every append. Each is updated in-place as
	// new events arrive.
	readonly eventsByRun: Map<string, RunEvent[]>;
	readonly latestFaceletByRun: Map<string, string>;
	readonly runStatusByRun: Map<string, RunStatus>;
	readonly toolCallCountByRun: Map<string, number>;
	disconnect(): void;
}

export function createSessionSocket(workspace: string, session: string): SessionSocket {
	let events = $state<RunEvent[]>([]);
	let status = $state<SocketStatus>("idle");
	// Phase 8: per-run projections. Reactive maps so $derived consumers
	// re-compute exactly the rows they read.
	let eventsByRun = $state<Map<string, RunEvent[]>>(new Map());
	let latestFaceletByRun = $state<Map<string, string>>(new Map());
	let runStatusByRun = $state<Map<string, RunStatus>>(new Map());
	let toolCallCountByRun = $state<Map<string, number>>(new Map());
	let ws: WebSocket | null = null;
	let buffer: RunEvent[] = [];
	let flushScheduled = false;
	let reconnectAttempts = 0;
	let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
	let closed = false;

	function resetProjections() {
		eventsByRun = new Map();
		latestFaceletByRun = new Map();
		runStatusByRun = new Map();
		toolCallCountByRun = new Map();
	}

	function projectEvent(ev: RunEvent) {
		const rid = ev.run_id;
		if (!rid) return;
		// eventsByRun
		const prev = eventsByRun.get(rid);
		const next = prev ? [...prev, ev] : [ev];
		const m1 = new Map(eventsByRun);
		m1.set(rid, next);
		eventsByRun = m1;
		// latestFaceletByRun (fold result_state forward)
		if (typeof ev.result_state === "string") {
			const m2 = new Map(latestFaceletByRun);
			m2.set(rid, ev.result_state);
			latestFaceletByRun = m2;
		}
		// runStatusByRun
		if (ev.kind === "run_start") {
			const m3 = new Map(runStatusByRun);
			m3.set(rid, "running");
			runStatusByRun = m3;
		} else if (ev.kind === "run_end") {
			const m3 = new Map(runStatusByRun);
			m3.set(rid, "ended");
			runStatusByRun = m3;
		} else if (ev.kind === "run_cancelled") {
			const m3 = new Map(runStatusByRun);
			m3.set(rid, "cancelled");
			runStatusByRun = m3;
		}
		// toolCallCountByRun
		if (ev.kind === "tool_call") {
			const m4 = new Map(toolCallCountByRun);
			m4.set(rid, (m4.get(rid) ?? 0) + 1);
			toolCallCountByRun = m4;
		}
	}

	function scheduleFlush() {
		if (flushScheduled) return;
		flushScheduled = true;
		const cb = () => {
			flushScheduled = false;
			flush();
		};
		if (typeof requestAnimationFrame !== "undefined") {
			setTimeout(() => requestAnimationFrame(cb), 100);
		} else {
			setTimeout(cb, 100);
		}
	}

	function flush() {
		if (buffer.length === 0) return;
		for (const ev of buffer) projectEvent(ev);
		events = [...events, ...buffer];
		buffer = [];
	}

	function handleMessage(msg: RealtimeMessage) {
		switch (msg.type) {
			case "snapshot_start":
				events = [];
				buffer = [];
				resetProjections();
				return;
			case "event":
				buffer.push({ ...msg.event, run_id: msg.run_id });
				scheduleFlush();
				return;
			case "snapshot_end":
				flush();
				return;
			case "run_start":
				buffer.push({
					ts_ns: msg.ts_ns ?? Date.now() * 1e6,
					kind: "run_start",
					run_id: msg.run_id,
				});
				scheduleFlush();
				return;
			case "run_end":
				buffer.push({
					ts_ns: msg.ts_ns ?? Date.now() * 1e6,
					kind: "run_end",
					run_id: msg.run_id,
				});
				scheduleFlush();
				return;
			case "run_started":
			case "run_cancelled":
			case "run_ended":
			case "prompt_changed":
			case "prompt_deleted":
			case "agent_changed":
			case "agent_deleted":
			case "loop_started":
			case "loop_iteration_started":
			case "loop_iteration_completed":
			case "loop_spend_updated":
			case "loop_ended":
			case "resume_start":
			case "resume_end":
			case "resync":
			case "ping":
				return;
			default: {
				// Exhaustiveness guard: adding a new RealtimeMessage kind
				// must force handling here.
				const _exhaustive: never = msg;
				void _exhaustive;
				return;
			}
		}
	}

	function scheduleReconnect() {
		if (closed) return;
		status = "reconnecting";
		reconnectAttempts += 1;
		const delay = Math.min(30000, 3000 * Math.pow(1.5, reconnectAttempts - 1));
		reconnectTimer = setTimeout(connect, delay);
	}

	function connect() {
		if (closed) return;
		status = reconnectAttempts === 0 ? "connecting" : "reconnecting";
		try {
			ws = new WebSocket(wsUrl(workspace, session));
		} catch {
			scheduleReconnect();
			return;
		}
		ws.onopen = () => {
			reconnectAttempts = 0;
			status = "live";
		};
		ws.onmessage = (ev) => {
			let msg: RealtimeMessage;
			try {
				msg = JSON.parse(ev.data) as RealtimeMessage;
			} catch {
				return;
			}
			handleMessage(msg);
		};
		ws.onerror = () => {
			// onclose handles reconnect
		};
		ws.onclose = () => {
			ws = null;
			if (closed) {
				status = "closed";
				return;
			}
			scheduleReconnect();
		};
	}

	connect();

	return {
		get events() {
			return events;
		},
		get status() {
			return status;
		},
		get eventsByRun() {
			return eventsByRun;
		},
		get latestFaceletByRun() {
			return latestFaceletByRun;
		},
		get runStatusByRun() {
			return runStatusByRun;
		},
		get toolCallCountByRun() {
			return toolCallCountByRun;
		},
		disconnect() {
			closed = true;
			if (reconnectTimer) {
				clearTimeout(reconnectTimer);
				reconnectTimer = null;
			}
			if (ws) {
				try {
					ws.close();
				} catch {
					/* ignore */
				}
				ws = null;
			}
			status = "closed";
		},
	};
}

export interface WorkspaceSocket {
	readonly recent: RecentRun[];
	readonly status: SocketStatus;
	disconnect(): void;
	refresh(): Promise<void>;
}

export function createWorkspaceSocket(workspace: string): WorkspaceSocket {
	let recent = $state<RecentRun[]>([]);
	let status = $state<SocketStatus>("idle");
	let ws: WebSocket | null = null;
	let reconnectAttempts = 0;
	let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
	let closed = false;
	// Phase 5: track the server's epoch + last-seen seq so reconnects can
	// request a resume from the ring buffer. epoch !== currentEpoch on
	// reconnect = server restart → drop seq, request fresh snapshot.
	let serverEpoch: string | null = null;
	let lastSeq: number = 0;

	async function refresh() {
		// Capture the selected workspace at refresh-start. On rapid A->B->A
		// switching, an A-socket's in-flight refresh can land *after* the user
		// has switched to B and overwrite B's runs into ui.activeRuns. Gate the
		// write on ui.selectedWorkspaceId still matching this socket's workspace.
		try {
			const [rs, active, activeLoops] = await Promise.all([
				runStore.recent(workspace, 50),
				runStore.active(),
				// Cross-workspace — the loop set lives globally because the
				// kill switch + spend chip span every workspace. Errors are
				// non-fatal: missing loops on reconnect just mean the next
				// `loop_*` event will fill the map back in.
				evolutionStore.active().catch(() => [] as ActiveLoopMeta[]),
			]);
			// Only write into shared ui.activeRuns if this socket's workspace
			// is still the selected one. recent[] is local to this socket so
			// it's always safe to update.
			recent = rs;
			if (
				ui.selectedWorkspaceId !== null &&
				ui.selectedWorkspaceId !== workspace
			) {
				return;
			}
			const next = new Map<string, ActiveRunMeta>();
			for (const a of active) {
				if (a.workspace === workspace) next.set(a.run_id, a);
			}
			ui.activeRuns = next;

			// Rebuild ui.activeLoops from /api/loops/active. Every loop is
			// represented globally (cross-workspace) so a single rebuild
			// here covers reconnect-while-loops-are-running cases for any
			// workspace. The map is keyed by loop_id, not workspace.
			const nextLoops = new Map<string, LoopMeta>();
			for (const lp of activeLoops) {
				nextLoops.set(lp.loop_id, {
					loop_id: lp.loop_id,
					workspace: lp.workspace,
					target_prompt_id: lp.target_prompt_id,
					iteration: lp.iteration,
					iteration_budget: lp.iteration_budget,
					cost_used_usd: lp.cost_used_usd,
					cost_budget_usd: lp.cost_budget_usd,
					last_score: lp.score,
				});
			}
			ui.activeLoops = nextLoops;
		} catch {
			/* ignore */
		}
	}

	function scheduleReconnect() {
		if (closed) return;
		status = "reconnecting";
		reconnectAttempts += 1;
		const delay = Math.min(30000, 3000 * Math.pow(1.5, reconnectAttempts - 1));
		reconnectTimer = setTimeout(connect, delay);
	}

	function rememberSeq(msg: RealtimeMessage) {
		// Phase 5: track epoch/seq from the workspace channel so reconnect
		// can pass `since_epoch`/`since_seq`.
		if ("epoch" in msg && typeof msg.epoch === "string") {
			if (serverEpoch !== msg.epoch) {
				serverEpoch = msg.epoch;
				lastSeq = 0;
			}
		}
		if ("seq" in msg && typeof msg.seq === "number" && msg.seq > lastSeq) {
			lastSeq = msg.seq;
		}
	}

	function handleMessage(msg: RealtimeMessage) {
		rememberSeq(msg);
		// Phase 5 protocol messages.
		if (msg.type === "resume_start" || msg.type === "resume_end") {
			// Bracket markers around replayed messages — nothing to do at
			// the consumer layer; the replayed messages themselves drive UI.
			return;
		}
		if (msg.type === "resync") {
			// Server has changed epoch (or our seq is out of ring): we
			// don't know what we missed. Bump every typed counter so
			// every cache refetches. New epoch is recorded by
			// rememberSeq above.
			invalidate.all();
			ui.bumpReload();
			void refresh();
			return;
		}
		if (msg.type === "run_started") {
			const next = new Map(ui.activeRuns);
			const meta = msg.meta ?? {};
			const inferredKind =
				msg.kind ??
				(typeof meta.kind === "string" ? meta.kind : undefined) ??
				(typeof meta.provider === "string" ? meta.provider : undefined) ??
				"unknown";
			next.set(msg.run_id, {
				run_id: msg.run_id,
				workspace: msg.workspace,
				session_id: msg.session_id,
				kind: inferredKind,
				started_ns: msg.ts_ns ?? Date.now() * 1e6,
				parent_run_id: null,
				sweep_id: null,
				meta,
			});
			ui.activeRuns = next;
			void refresh();
		} else if (msg.type === "run_cancelled" || msg.type === "run_ended") {
			const next = new Map(ui.activeRuns);
			next.delete(msg.run_id);
			ui.activeRuns = next;
			void refresh();
			// Phase 7: typed bump only the runs counter for this workspace
			// instead of the global reloadVersion — prompt/agent lists no
			// longer refetch on every run completion. `bumpReload` is kept
			// alongside for any consumer that hasn't migrated yet; it's
			// idempotent so the cost is one extra read on listeners that
			// subscribe to both.
			invalidate.runs.bump(msg.workspace);
			ui.bumpReload();
		} else if (msg.type === "prompt_deleted") {
			// If the deleted prompt was the user's active selection, clear
			// it before bumping reload — otherwise the wizard / inspector
			// re-fetch with a now-stale id and 404. The activePromptId
			// setter cascades into clearing activePromptVersionId.
			if (ui.activePromptId === msg.prompt_id) ui.activePromptId = null;
			invalidate.prompts.bump(msg.workspace);
			ui.bumpReload();
		} else if (msg.type === "agent_deleted") {
			if (ui.activeAgentId === msg.agent_id) ui.activeAgentId = null;
			invalidate.agents.bump(msg.workspace);
			ui.bumpReload();
		} else if (msg.type === "prompt_changed") {
			invalidate.prompts.bump(msg.workspace);
			ui.bumpReload();
		} else if (msg.type === "agent_changed") {
			invalidate.agents.bump(msg.workspace);
			ui.bumpReload();
		} else if (msg.type === "loop_started") {
			// `iteration: -1` until the first iteration starts — distinguishes
			// "loop is queued" from "loop is mid-iteration N" in chrome.
			const next = new Map(ui.activeLoops);
			next.set(msg.loop_id, {
				loop_id: msg.loop_id,
				workspace,
				target_prompt_id: msg.target_prompt_id,
				iteration: -1,
				iteration_budget: msg.iteration_budget,
				cost_used_usd: 0,
				cost_budget_usd: msg.cost_budget_usd,
				last_score: null,
			});
			ui.activeLoops = next;
		} else if (msg.type === "loop_iteration_started") {
			const cur = ui.activeLoops.get(msg.loop_id);
			if (cur) {
				const next = new Map(ui.activeLoops);
				next.set(msg.loop_id, {
					...cur,
					iteration: msg.iteration,
					cost_used_usd: msg.cost_used_usd,
					cost_budget_usd: msg.cost_budget_usd,
				});
				ui.activeLoops = next;
			}
		} else if (msg.type === "loop_iteration_completed") {
			const cur = ui.activeLoops.get(msg.loop_id);
			if (cur) {
				const next = new Map(ui.activeLoops);
				next.set(msg.loop_id, {
					...cur,
					iteration: msg.iteration,
					cost_used_usd: msg.cost_used_usd,
					cost_budget_usd: msg.cost_budget_usd,
					last_score: msg.score,
				});
				ui.activeLoops = next;
			}
			// Solver run terminated → run-list rolls into recent. Bump the
			// runs counter so RunRow's `loop` Pill shows up on the new row.
			invalidate.runs.bump(workspace);
		} else if (msg.type === "loop_spend_updated") {
			const cur = ui.activeLoops.get(msg.loop_id);
			if (cur) {
				const next = new Map(ui.activeLoops);
				next.set(msg.loop_id, {
					...cur,
					cost_used_usd: msg.cost_used_usd,
					cost_budget_usd: msg.cost_budget_usd,
				});
				ui.activeLoops = next;
			}
		} else if (msg.type === "loop_ended") {
			const next = new Map(ui.activeLoops);
			next.delete(msg.loop_id);
			ui.activeLoops = next;
			// Loop's runs may have updated meta on completion (e.g. final
			// solver run) — refresh the recent list.
			invalidate.runs.bump(workspace);
			ui.bumpReload();
		}
	}

	function connect() {
		if (closed) return;
		status = reconnectAttempts === 0 ? "connecting" : "reconnecting";
		try {
			// Phase 5: pass `since_epoch` + `since_seq` so the server can
			// replay the gap if we're still within the ring buffer. First
			// connect (no epoch yet) → server returns `resync` with the
			// initial epoch; subsequent reconnects either resume cleanly
			// or get a `resync` we treat as "reload everything".
			const resume =
				serverEpoch !== null && lastSeq > 0
					? { epoch: serverEpoch, seq: lastSeq }
					: undefined;
			ws = new WebSocket(wsWorkspaceUrl(workspace, resume));
		} catch {
			scheduleReconnect();
			return;
		}
		ws.onopen = () => {
			reconnectAttempts = 0;
			status = "live";
			void refresh();
		};
		ws.onmessage = (ev) => {
			let msg: RealtimeMessage;
			try {
				msg = JSON.parse(ev.data) as RealtimeMessage;
			} catch {
				return;
			}
			handleMessage(msg);
		};
		ws.onerror = () => {};
		ws.onclose = () => {
			ws = null;
			if (closed) {
				status = "closed";
				return;
			}
			scheduleReconnect();
		};
	}

	connect();

	return {
		get recent() {
			return recent;
		},
		get status() {
			return status;
		},
		refresh,
		disconnect() {
			closed = true;
			if (reconnectTimer) {
				clearTimeout(reconnectTimer);
				reconnectTimer = null;
			}
			if (ws) {
				try {
					ws.close();
				} catch {
					/* ignore */
				}
				ws = null;
			}
			status = "closed";
		},
	};
}


export interface UiSocket {
	readonly status: SocketStatus;
	disconnect(): void;
}

/**
 * Player-piano UI command channel. One un-scoped WS per dashboard
 * tab; commands are applied through the existing `ui` setter
 * cascade in `uiCommands.applyUiCommand`. No resume protocol —
 * commands are transient navigation, not durable state, so a
 * reconnect simply picks up the next publish.
 *
 * The `followLlm` gate lives inside `applyUiCommand`, not here, so
 * toggling follow-mode off doesn't tear the socket down — commands
 * keep arriving and are simply no-op'd. Cheaper than a re-handshake
 * every time the user flips the toggle.
 */
export function createUiSocket(): UiSocket {
	let status = $state<SocketStatus>("idle");
	let ws: WebSocket | null = null;
	let reconnectAttempts = 0;
	let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
	let closed = false;

	function scheduleReconnect() {
		if (closed) return;
		status = "reconnecting";
		reconnectAttempts += 1;
		const delay = Math.min(30_000, 250 * 2 ** Math.min(reconnectAttempts, 7));
		reconnectTimer = setTimeout(connect, delay);
	}

	function connect() {
		if (closed) return;
		status = reconnectAttempts === 0 ? "connecting" : "reconnecting";
		try {
			ws = new WebSocket(wsUiUrl());
		} catch {
			scheduleReconnect();
			return;
		}
		ws.onopen = () => {
			reconnectAttempts = 0;
			status = "live";
		};
		ws.onmessage = (ev) => {
			let cmd: UiCommand;
			try {
				cmd = JSON.parse(ev.data) as UiCommand;
			} catch {
				return;
			}
			applyUiCommand(cmd);
		};
		ws.onerror = () => {};
		ws.onclose = () => {
			ws = null;
			if (closed) {
				status = "closed";
				return;
			}
			scheduleReconnect();
		};
	}

	connect();

	return {
		get status() {
			return status;
		},
		disconnect() {
			closed = true;
			if (reconnectTimer) {
				clearTimeout(reconnectTimer);
				reconnectTimer = null;
			}
			if (ws) {
				try {
					ws.close();
				} catch {
					/* ignore */
				}
				ws = null;
			}
			status = "closed";
		},
	};
}
