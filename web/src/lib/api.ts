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
	prompt_id: string | null;
	prompt_version_id: string | null;
	agent_id: string | null;
	parent_run_id: string | null;
	sweep_id: string | null;
	// Loop attribution — populated when the run was launched by an
	// evolution loop. `kind === "orchestrator"` flags the orchestrator's
	// own LLM-call run; `null` (or any other value) is a solver run.
	loop_id?: string | null;
	iteration_index?: number | null;
	kind?: string | null;
}

export interface RecentRun extends RunSummary {
	session_id: string;
	workspace: string;
	meta?: Record<string, unknown>;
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

// Mirrors `GET /api/loops/active`. The TopBar EmergencyStopButton reads
// this on mount + after a hard refresh so the kill switch is reachable
// before any WS event lands.
export interface ActiveLoopMeta {
	loop_id: string;
	workspace: string;
	target_prompt_id: string;
	iteration: number;
	iteration_budget: number;
	cost_used_usd: number;
	cost_budget_usd: number;
	score: number | null;
}

// One iteration of an evolution loop — mirrors the dataclass in
// packages/observe/src/observe/evolution.py.
export interface LoopIteration {
	index: number;
	version_id: string;
	run_id: string | null;
	orchestrator_run_id: string | null;
	score: number | null;
	is_solved: boolean | null;
	cost_usd: number | null;
	orchestrator_cost_usd: number | null;
	tokens_in: number | null;
	tokens_out: number | null;
	turns: number | null;
	started_ns: number;
	ended_ns: number | null;
}

export type LoopStatus =
	| "running"
	| "done"
	| "failed"
	| "cancelled"
	| "budget_exhausted";

// Mirrors `GET /api/workspaces/{ws}/loops/{id}`.
export interface EvolutionLoop {
	id: string;
	workspace: string;
	target_prompt_id: string;
	orchestrator_agent_id: string;
	solver_agent_id: string;
	iteration_budget: number;
	cost_budget_usd: number;
	session_id: string;
	status: LoopStatus;
	score_target: number | null;
	cost_used_usd: number;
	tokens_in_total: number;
	tokens_out_total: number;
	iterations: LoopIteration[];
	started_ns: number;
	stopped_ns: number | null;
	failure_reason: string | null;
	stop_reason: string | null;
	consecutive_failures: number;
}

// POST body for `/api/workspaces/{ws}/loops`.
export interface LoopStartRequest {
	target_prompt_id: string;
	orchestrator_agent_id: string;
	solver_agent_id: string;
	iteration_budget: number;
	cost_budget_usd: number;
	score_target?: number | null;
}

// Result of `/api/loops/stop_all` and the per-workspace variant.
export interface StopAllResult {
	stopped: string[];
	orphaned: string[];
}

export interface PromptVersion {
	id: string;
	name: string;
	body: string;
	variables: string[];
	version: number;
	parent_version_id: string | null;
	created_ns: number;
}

export interface Prompt {
	id: string;
	name: string;
	head_version_id: string;
	versions: PromptVersion[];
}

// Mirrors the server-side return of GET /api/workspaces/{ws}/prompts —
// see PromptStore.list() in packages/observe/src/observe/prompts.py.
export interface PromptListItem {
	id: string;
	name: string;
	head_version_id: string;
	version: number;
	n_versions: number;
	created_ns: number;
	// Server-derived from workspace references. "coach" if any
	// orchestrator agent links to this prompt; "target" if any solver
	// agent links to this prompt OR if any loop targets it. Both can
	// be true. See api.py:api_list_prompts for the join logic.
	// Returned by the legacy mixed endpoint only — the typed coach/
	// target list endpoints derive their own scope and omit `roles`.
	roles?: string[];
}

// Returned by GET /api/workspaces/{ws}/target-prompts — see
// TargetPromptView in packages/dashboard/src/dashboard/services/
// target_prompts.py. Run-stat aggregates roll up the workspace's
// recent runs against this prompt id.
export interface TargetPromptListItem extends PromptListItem {
	kind: "target";
	n_runs: number;
	n_solved: number;
	total_cost_usd: number;
}

// Returned by GET /api/workspaces/{ws}/coach-prompts — see
// CoachPromptView in packages/dashboard/src/dashboard/services/
// coach_prompts.py. The 1-to-many cardinality (one coach prompt
// linked from N orchestrator agents) is the canonical reason this
// count is the divergent stats column for coach.
export interface CoachPromptListItem extends PromptListItem {
	kind: "coach";
	linked_agent_count: number;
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
	score: number | null;
	comments: { ts_ns: number; author: string; body: string }[];
	updated_ns: number;
}

// Mirrors the server-side dataclass in packages/observe/src/observe/models.py
// (returned by GET /api/models). `family` is the catalog axis (openai /
// anthropic / fake); the runtime *driver* (openai / claude_code / fake)
// is a separate axis — see ModelRegistry.providerOf().
export interface Capabilities {
	text: boolean;
	thinking: boolean;
	streaming: boolean;
	parallel_tools: boolean;
	structured_output: boolean;
	cache_input: boolean;
}
export interface Pricing {
	input_per_million_usd: number;
	output_per_million_usd: number;
	cached_input_per_million_usd: number | null;
}
export interface ModelInfo {
	id: string;
	family: string;
	display_name: string;
	aliases: string[];
	pricing: Pricing;
	capabilities: Capabilities;
	series_color: string;
	notes: string;
}

// Phase 5: every workspace-channel message carries `epoch`/`seq`/`ts_ns`.
// Session-channel messages are unchanged (snapshot_start/snapshot_end already
// covers reconnect via the durable JSONL).
interface WsEnvelope {
	epoch?: string;
	seq?: number;
	ts_ns?: number;
}

export type RealtimeMessage =
	| { type: "snapshot_start" }
	| { type: "snapshot_end" }
	| { type: "event"; run_id: string; event: RunEvent }
	| { type: "run_start"; run_id: string; ts_ns?: number }
	| { type: "run_end"; run_id: string; ts_ns?: number }
	| ({ type: "run_started"; run_id: string; workspace: string; session_id: string; kind?: string; meta?: Record<string, unknown> } & WsEnvelope)
	| ({ type: "run_cancelled"; run_id: string; workspace: string; session_id?: string } & WsEnvelope)
	| ({ type: "run_ended"; run_id: string; workspace: string; session_id: string } & WsEnvelope)
	| ({ type: "prompt_changed"; workspace: string; prompt_id: string; head_version_id?: string } & WsEnvelope)
	| ({ type: "prompt_deleted"; workspace: string; prompt_id: string } & WsEnvelope)
	| ({ type: "agent_changed"; workspace: string; agent_id: string } & WsEnvelope)
	| ({ type: "agent_deleted"; workspace: string; agent_id: string } & WsEnvelope)
	// Loop lifecycle events. The orchestrator service publishes these
	// for every state transition; the frontend mirrors them into
	// `ui.activeLoops` so every chrome surface re-renders within a
	// frame. Both `solver_run_id` and `orchestrator_run_id` are
	// included in the per-iteration events so the inspector can
	// deep-link to either run.
	| ({ type: "loop_started"; loop_id: string; target_prompt_id: string; iteration_budget: number; cost_budget_usd: number; score_target: number | null } & WsEnvelope)
	| ({ type: "loop_iteration_started"; loop_id: string; iteration: number; run_id: string; solver_run_id: string; orchestrator_run_id: string | null; version_id: string; cost_used_usd: number; cost_budget_usd: number } & WsEnvelope)
	| ({ type: "loop_iteration_completed"; loop_id: string; iteration: number; run_id: string; solver_run_id: string; orchestrator_run_id: string | null; score: number; is_solved: boolean; cost_used_usd: number; cost_budget_usd: number; tokens_in_total: number; tokens_out_total: number } & WsEnvelope)
	| ({ type: "loop_spend_updated"; loop_id: string; cost_used_usd: number; cost_budget_usd: number; tokens_in_total: number; tokens_out_total: number } & WsEnvelope)
	| ({ type: "loop_ended"; loop_id: string; status: LoopStatus; stop_reason: string | null; failure_reason?: string | null; cost_used_usd?: number; tokens_in_total?: number; tokens_out_total?: number; stopped_runs?: string[]; orphaned_runs?: string[] } & WsEnvelope)
	// Phase 5: resume protocol bracket messages.
	| { type: "resume_start"; epoch: string; from_seq: number }
	| { type: "resume_end"; epoch: string; seq: number }
	| { type: "resync"; epoch: string; seq: number; reason?: "fresh" | "epoch_mismatch" | "out_of_ring" }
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

/**
 * Render a user-facing error message from any thrown value. Specifically
 * handles ApiError's `HTTP <status>: <json|text>` shape — extracts the
 * `detail` field from a FastAPI JSON body and translates known
 * actionable failures (e.g. the launch-gate 403) into prose. Anything
 * unrecognized passes through unchanged so we don't accidentally mask a
 * real error behind a generic "something went wrong".
 */
export function humanizeApiError(err: unknown): string {
	const msg = err instanceof Error ? err.message : String(err);
	const m = msg.match(/^HTTP\s+(\d+):\s*(.*)$/s);
	if (!m) return msg;
	const status = m[1];
	let detail = m[2];
	try {
		const parsed = JSON.parse(detail);
		if (parsed && typeof parsed.detail === "string") detail = parsed.detail;
	} catch {
		/* leave detail as-is */
	}
	// Launch-gate 403 is the most user-visible failure when running the
	// dashboard locally — `make serve` should set the env var, but if it
	// drifts (or another entrypoint is used) the entire write surface
	// 403s. Surface a single human-readable line instead of the raw
	// FastAPI JSON.
	if (status === "403" && /control endpoints disabled/i.test(detail)) {
		return "Read-only mode — set RUBIKS_DASHBOARD_ALLOW_LAUNCH=1 (or run `make serve`) to enable writes.";
	}
	return `${status} · ${detail}`;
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

export function wsWorkspaceUrl(
	workspace: string,
	resume?: { epoch: string; seq: number },
): string {
	const path = `/ws/workspaces/${encodeURIComponent(workspace)}`;
	const query = resume
		? `?since_epoch=${encodeURIComponent(resume.epoch)}&since_seq=${resume.seq}`
		: "";
	if (typeof window === "undefined") {
		return `ws://localhost:8000${path}${query}`;
	}
	const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
	return `${proto}//${window.location.host}${path}${query}`;
}

/**
 * Player-piano UI command channel. A single un-scoped WS that an
 * external driver (mcp_control or any HTTP caller) publishes to via
 * `POST /api/ui/command`. No resume protocol — UI commands are
 * transient navigation, not durable state.
 */
export function wsUiUrl(): string {
	if (typeof window === "undefined") {
		return "ws://localhost:8000/ws/ui";
	}
	const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
	return `${proto}//${window.location.host}/ws/ui`;
}
