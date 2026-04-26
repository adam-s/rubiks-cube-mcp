import {
	wsWorkspaceUrl,
	wsUrl,
	type ActiveRunMeta,
	type RealtimeMessage,
	type RecentRun,
	type RunEvent,
} from "$lib/api";
import { runStore } from "$lib/assets/RunStore";
import { ui } from "$lib/stores/ui.svelte";

export type SocketStatus = "idle" | "connecting" | "live" | "reconnecting" | "closed";

export interface SessionSocket {
	readonly events: RunEvent[];
	readonly status: SocketStatus;
	disconnect(): void;
}

export function createSessionSocket(workspace: string, session: string): SessionSocket {
	let events = $state<RunEvent[]>([]);
	let status = $state<SocketStatus>("idle");
	let ws: WebSocket | null = null;
	let buffer: RunEvent[] = [];
	let flushScheduled = false;
	let reconnectAttempts = 0;
	let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
	let closed = false;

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
		events = [...events, ...buffer];
		buffer = [];
	}

	function handleMessage(msg: RealtimeMessage) {
		switch (msg.type) {
			case "snapshot_start":
				events = [];
				buffer = [];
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

	async function refresh() {
		// Capture the selected workspace at refresh-start. On rapid A->B->A
		// switching, an A-socket's in-flight refresh can land *after* the user
		// has switched to B and overwrite B's runs into ui.activeRuns. Gate the
		// write on ui.selectedWorkspaceId still matching this socket's workspace.
		try {
			const [rs, active] = await Promise.all([
				runStore.recent(workspace, 50),
				runStore.active(),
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

	function handleMessage(msg: RealtimeMessage) {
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
		}
	}

	function connect() {
		if (closed) return;
		status = reconnectAttempts === 0 ? "connecting" : "reconnecting";
		try {
			ws = new WebSocket(wsWorkspaceUrl(workspace));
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
