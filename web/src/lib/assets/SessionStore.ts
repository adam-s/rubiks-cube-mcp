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

	get(_session_id: string, _opts: { workspace: string }): Promise<SessionSummary> {
		return Promise.reject(new Error("SessionStore.get not implemented"));
	}

	put(_session: SessionSummary, _opts: { workspace: string }): Promise<SessionSummary> {
		// Sessions are created implicitly on the first run launch.
		return Promise.reject(new Error("SessionStore.put not implemented"));
	}

	exists(session_id: string, opts: { workspace: string }): Promise<boolean> {
		return this.list(opts).then((ss) => ss.some((s) => s.session_id === session_id));
	}

	delete(_session_id: string, _opts: { workspace: string }): Promise<void> {
		return Promise.reject(new Error("SessionStore.delete not implemented"));
	}
}

export const sessionStore = new SessionStore();
