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
  project: string;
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
  project: string;
}

export interface ActiveRunMeta {
  run_id: string;
  project: string;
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

export interface LaunchSpec {
  project: string;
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
  project: string;
  session_id: string;
  sweep_id: string | null;
}

export type RealtimeMessage =
  | { type: "snapshot_start" }
  | { type: "snapshot_end" }
  | { type: "event"; run_id: string; event: RunEvent }
  | { type: "run_start"; run_id: string; ts_ns?: number }
  | { type: "run_end"; run_id: string; ts_ns?: number }
  | { type: "run_started"; run_id: string; project: string; session_id: string; meta?: Record<string, unknown>; ts_ns?: number }
  | { type: "run_cancelled"; run_id: string; project: string; ts_ns?: number }
  | { type: "run_ended"; run_id: string; project: string; session_id: string; ts_ns?: number }
  | { type: "ping" };

export async function listProjects(fetchFn: typeof fetch = fetch): Promise<string[]> {
  const r = await fetchFn('/api/projects');
  if (!r.ok) throw new Error(`listProjects ${r.status}`);
  return r.json();
}

export async function listSessions(
  project: string,
  fetchFn: typeof fetch = fetch
): Promise<SessionSummary[]> {
  const r = await fetchFn(`/api/projects/${project}/sessions`);
  if (!r.ok) throw new Error(`listSessions ${r.status}`);
  return r.json();
}

export async function listRuns(
  project: string,
  session: string,
  fetchFn: typeof fetch = fetch
): Promise<RunSummary[]> {
  const r = await fetchFn(`/api/projects/${project}/sessions/${session}/runs`);
  if (!r.ok) throw new Error(`listRuns ${r.status}`);
  return r.json();
}

export async function getRun(
  project: string,
  session: string,
  run_id: string,
  fetchFn: typeof fetch = fetch
): Promise<RunDetail> {
  const r = await fetchFn(`/api/projects/${project}/sessions/${session}/runs/${run_id}`);
  if (!r.ok) throw new Error(`getRun ${r.status}`);
  return r.json();
}

export async function getRunSummary(
  project: string,
  session: string,
  run_id: string,
  fetchFn: typeof fetch = fetch
): Promise<RunSummaryDetail> {
  const r = await fetchFn(`/api/projects/${project}/sessions/${session}/runs/${run_id}/summary`);
  if (!r.ok) throw new Error(`getRunSummary ${r.status}`);
  return r.json();
}

/**
 * Build a WebSocket URL for the session stream. Uses the current page origin so
 * the Vite dev proxy (which already forwards /ws to ws://localhost:8000) and a
 * production deployment from the same origin both Just Work.
 */
export function wsUrl(project: string, session: string): string {
  if (typeof window === "undefined") {
    return `ws://localhost:8000/ws/projects/${encodeURIComponent(project)}/sessions/${encodeURIComponent(session)}`;
  }
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}/ws/projects/${encodeURIComponent(project)}/sessions/${encodeURIComponent(session)}`;
}

export function wsProjectUrl(project: string): string {
  if (typeof window === "undefined") {
    return `ws://localhost:8000/ws/projects/${encodeURIComponent(project)}`;
  }
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}/ws/projects/${encodeURIComponent(project)}`;
}

async function jsonOrThrow<T>(label: string, r: Response): Promise<T> {
  if (!r.ok) throw new Error(`${label} ${r.status}`);
  return r.json() as Promise<T>;
}

export async function listPrompts(
  project: string,
  fetchFn: typeof fetch = fetch
): Promise<PromptListItem[]> {
  return jsonOrThrow("listPrompts", await fetchFn(`/api/projects/${project}/prompts`));
}

export async function getPrompt(
  project: string,
  prompt_id: string,
  fetchFn: typeof fetch = fetch
): Promise<Prompt> {
  return jsonOrThrow(
    "getPrompt",
    await fetchFn(`/api/projects/${project}/prompts/${prompt_id}`)
  );
}

export async function createOrVersionPrompt(
  project: string,
  body: { id?: string; name?: string; body: string; tags?: string[]; variables?: string[] },
  fetchFn: typeof fetch = fetch
): Promise<Prompt> {
  return jsonOrThrow(
    "createOrVersionPrompt",
    await fetchFn(`/api/projects/${project}/prompts`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
    })
  );
}

export async function listAgents(
  project: string,
  fetchFn: typeof fetch = fetch
): Promise<Agent[]> {
  return jsonOrThrow("listAgents", await fetchFn(`/api/projects/${project}/agents`));
}

export async function getAgent(
  project: string,
  agent_id: string,
  fetchFn: typeof fetch = fetch
): Promise<Agent> {
  return jsonOrThrow(
    "getAgent",
    await fetchFn(`/api/projects/${project}/agents/${agent_id}`)
  );
}

export async function createAgent(
  project: string,
  body: Partial<Agent> & { name: string; provider: string },
  fetchFn: typeof fetch = fetch
): Promise<Agent> {
  return jsonOrThrow(
    "createAgent",
    await fetchFn(`/api/projects/${project}/agents`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
    })
  );
}

export async function updateAgent(
  project: string,
  agent_id: string,
  body: Partial<Agent>,
  fetchFn: typeof fetch = fetch
): Promise<Agent> {
  return jsonOrThrow(
    "updateAgent",
    await fetchFn(`/api/projects/${project}/agents/${agent_id}`, {
      method: "PUT",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
    })
  );
}

export async function launchRun(
  spec: LaunchSpec,
  fetchFn: typeof fetch = fetch
): Promise<LaunchResult[]> {
  return jsonOrThrow(
    "launchRun",
    await fetchFn(`/api/projects/${spec.project}/runs`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(spec),
    })
  );
}

export async function cancelRun(
  run_id: string,
  fetchFn: typeof fetch = fetch
): Promise<{ cancelled: boolean; run_id: string }> {
  return jsonOrThrow(
    "cancelRun",
    await fetchFn(`/api/runs/${run_id}/cancel`, { method: "POST" })
  );
}

export async function listActiveRuns(
  fetchFn: typeof fetch = fetch
): Promise<ActiveRunMeta[]> {
  return jsonOrThrow("listActiveRuns", await fetchFn(`/api/runs/active`));
}

export async function listRecentRuns(
  project: string,
  limit = 50,
  fetchFn: typeof fetch = fetch
): Promise<RecentRun[]> {
  return jsonOrThrow(
    "listRecentRuns",
    await fetchFn(`/api/projects/${project}/runs/recent?limit=${limit}`)
  );
}
