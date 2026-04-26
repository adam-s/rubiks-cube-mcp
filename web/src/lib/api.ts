// Shared types + a single fetch helper.
// Per-asset routes live in `web/src/lib/assets/`.

export interface SessionSummary {
	session_id: string;
	started_ns: number | null;
	n_runs: number;
}

export interface RunSummary {
	run_id: string;
	started_ns: number | null;
	status: string;
	n_events: number;
}

export interface RunEvent {
	ts_ns: number;
	kind: string;
	run_id?: string;
	tool?: string;
	args?: Record<string, unknown>;
	result?: unknown;
	result_state?: string;
	error?: string;
	is_solved?: boolean;
	[k: string]: unknown;
}

export interface RunDetail {
	events: RunEvent[];
}

export interface RunSummaryDetail {
	run_id: string;
	workspace: string;
	session_id: string;
	status: string;
	is_solved: boolean;
	final_facelet: string | null;
	turns: number;
	tokens_in: number;
	tokens_out: number;
	cost_usd: number;
	tool_call_count: number;
	tool_call_errors: number;
	started_ns: number | null;
	ended_ns: number | null;
	duration_ms: number | null;
	model: string | null;
	provider: string | null;
}

export interface RecentRun extends RunSummary {
	session_id: string;
	workspace: string;
}

export interface ActiveRunMeta {
	run_id: string;
	workspace: string;
	session_id: string;
	kind: string;
	started_ns: number;
	parent_run_id: string | null;
	sweep_id: string | null;
	meta: Record<string, unknown>;
}

export interface PromptVersion {
	id: string;
	name: string;
	body: string;
	variables: string[];
	version: number;
	parent_version_id: string | null;
	created_ns: number;
	tags: string[];
}

export interface Prompt {
	id: string;
	name: string;
	head_version_id: string;
	versions: PromptVersion[];
}

export interface PromptListItem {
	id: string;
	name: string;
	head_version_id: string;
	version: number;
}

export interface Agent {
	id: string;
	name: string;
	provider: string;
	model: string | null;
	tool_set: string | null;
	prompt_id: string | null;
	default_config: Record<string, unknown>;
	kind: string;
	created_ns: number;
	updated_ns: number;
}

export interface Workspace {
	id: string;
	name: string;
	description: string;
	default_provider: string | null;
	default_model: string | null;
	default_tool_set: string | null;
	tags: string[];
	created_ns: number;
}

export interface LaunchSpec {
	workspace: string;
	agent_id?: string | null;
	provider?: string | null;
	model?: string | null;
	prompt_id?: string | null;
	prompt_version_id?: string | null;
	prompt_text?: string | null;
	tools?: string[] | null;
	config_override?: Record<string, unknown>;
	axes?: Record<string, unknown[]> | null;
	parent_run_id?: string | null;
	max_turns?: number | null;
	wall_seconds?: number | null;
	fake_scenario?: string | null;
	fake_seed?: number;
}

export interface LaunchResult {
	run_id: string;
	workspace: string;
	session_id: string;
	sweep_id: string | null;
}

export interface RunNotes {
	run_id: string;
	label: string;
	tags: string[];
	score: number | null;
	comments: { ts_ns: number; author: string; body: string }[];
	updated_ns: number;
}

export interface ModelInfo {
	provider: string;
	model: string;
	[k: string]: unknown;
}

export type RealtimeMessage =
	| { type: "snapshot_start" }
	| { type: "snapshot_end" }
	| { type: "event"; run_id: string; event: RunEvent }
	| { type: "run_start"; run_id: string; ts_ns?: number }
	| { type: "run_end"; run_id: string; ts_ns?: number }
	| { type: "run_started"; run_id: string; workspace: string; session_id: string; kind?: string; meta?: Record<string, unknown>; ts_ns?: number }
	| { type: "run_cancelled"; run_id: string; workspace: string; ts_ns?: number }
	| { type: "run_ended"; run_id: string; workspace: string; session_id: string; ts_ns?: number }
	| { type: "ping" };

/**
 * Shared fetch helper used by every asset store. Throws on non-2xx with
 * `{status, body}` semantics; parses JSON on success.
 */
export class ApiError extends Error {
	status: number;
	body: string;
	constructor(status: number, body: string) {
		super(`HTTP ${status}: ${body}`);
		this.status = status;
		this.body = body;
	}
}

export async function apiFetch<T>(
	path: string,
	init?: RequestInit,
	fetchFn?: typeof fetch,
): Promise<T> {
	const f = fetchFn ?? (globalThis.fetch as typeof fetch | undefined);
	if (typeof f !== "function") {
		throw new Error("apiFetch: no fetch available (running in SSR or pre-bootstrap?)");
	}
	const r = await f(path, init);
	if (!r.ok) {
		let body = "";
		try {
			body = await r.text();
		} catch {
			/* ignore */
		}
		throw new ApiError(r.status, body);
	}
	return r.json() as Promise<T>;
}

/**
 * Build a WebSocket URL for the session stream. Uses the current page origin so
 * the Vite dev proxy and a same-origin production deploy both Just Work.
 */
export function wsUrl(workspace: string, session: string): string {
	if (typeof window === "undefined") {
		return `ws://localhost:8000/ws/workspaces/${encodeURIComponent(workspace)}/sessions/${encodeURIComponent(session)}`;
	}
	const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
	return `${proto}//${window.location.host}/ws/workspaces/${encodeURIComponent(workspace)}/sessions/${encodeURIComponent(session)}`;
}

export function wsWorkspaceUrl(workspace: string): string {
	if (typeof window === "undefined") {
		return `ws://localhost:8000/ws/workspaces/${encodeURIComponent(workspace)}`;
	}
	const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
	return `${proto}//${window.location.host}/ws/workspaces/${encodeURIComponent(workspace)}`;
}
