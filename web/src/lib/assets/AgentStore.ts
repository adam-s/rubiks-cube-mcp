import { apiFetch, type Agent } from "$lib/api";

export type AgentPutBody = Partial<Agent> & { name: string; provider: string };

export class AgentStore {
	constructor(private fetchFn?: typeof fetch) {}

	list(opts: { workspace: string }): Promise<Agent[]> {
		return apiFetch<Agent[]>(
			`/api/workspaces/${encodeURIComponent(opts.workspace)}/agents`,
			undefined,
			this.fetchFn,
		);
	}

	get(agent_id: string, opts: { workspace: string }): Promise<Agent> {
		return apiFetch<Agent>(
			`/api/workspaces/${encodeURIComponent(opts.workspace)}/agents/${encodeURIComponent(agent_id)}`,
			undefined,
			this.fetchFn,
		);
	}

	put(payload: { workspace: string; agent: AgentPutBody }): Promise<Agent> {
		return apiFetch<Agent>(
			`/api/workspaces/${encodeURIComponent(payload.workspace)}/agents`,
			{
				method: "POST",
				headers: { "content-type": "application/json" },
				body: JSON.stringify(payload.agent),
			},
			this.fetchFn,
		);
	}

	update(
		agent_id: string,
		body: Partial<Agent>,
		opts: { workspace: string },
	): Promise<Agent> {
		return apiFetch<Agent>(
			`/api/workspaces/${encodeURIComponent(opts.workspace)}/agents/${encodeURIComponent(agent_id)}`,
			{
				method: "PUT",
				headers: { "content-type": "application/json" },
				body: JSON.stringify(body),
			},
			this.fetchFn,
		);
	}

	exists(agent_id: string, opts: { workspace: string }): Promise<boolean> {
		return this.get(agent_id, opts)
			.then(() => true)
			.catch((e) => {
				if ((e as { status?: number }).status === 404) return false;
				throw e;
			});
	}

	delete(_agent_id: string, _opts: { workspace: string }): Promise<void> {
		return Promise.reject(new Error("AgentStore.delete not implemented"));
	}
}

export const agentStore = new AgentStore();
