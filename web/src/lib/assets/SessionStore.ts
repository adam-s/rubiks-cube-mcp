import { apiFetch, type SessionSummary } from "$lib/api";

export class SessionStore {
	constructor(private fetchFn?: typeof fetch) {}

	list(opts: { workspace: string }): Promise<SessionSummary[]> {
		return apiFetch<SessionSummary[]>(
			`/api/workspaces/${encodeURIComponent(opts.workspace)}/sessions`,
			undefined,
			this.fetchFn,
		);
	}

	exists(session_id: string, opts: { workspace: string }): Promise<boolean> {
		return this.list(opts).then((ss) => ss.some((s) => s.session_id === session_id));
	}
}

export const sessionStore = new SessionStore();
