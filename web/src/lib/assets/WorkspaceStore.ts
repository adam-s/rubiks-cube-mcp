import { apiFetch, type Workspace } from "$lib/api";
import { dedupe } from "./dedup";

export class WorkspaceStore {
	private listDedup = dedupe<Workspace[]>();

	constructor(private fetchFn?: typeof fetch) {}

	list(): Promise<Workspace[]> {
		// Multiple components (TopBar, Sidebar) read this on mount and on
		// every reloadVersion bump. Dedup collapses simultaneous callers.
		return this.listDedup.run("all", () =>
			apiFetch<Workspace[]>(`/api/workspaces`, undefined, this.fetchFn),
		);
	}

	get(id: string): Promise<Workspace> {
		return apiFetch<Workspace>(
			`/api/workspaces/${encodeURIComponent(id)}`,
			undefined,
			this.fetchFn,
		);
	}

	exists(id: string): Promise<boolean> {
		return this.get(id)
			.then(() => true)
			.catch((e) => {
				if ((e as { status?: number }).status === 404) return false;
				throw e;
			});
	}

	put(workspace: Partial<Workspace> & { id: string }): Promise<Workspace> {
		// On create, POST /api/workspaces. On update, PUT /api/workspaces/{id}.
		// Caller decides via existence check; this `put` defaults to upsert via POST
		// on first write and PUT thereafter.
		return this.exists(workspace.id).then((ex) => {
			if (ex) {
				return apiFetch<Workspace>(
					`/api/workspaces/${encodeURIComponent(workspace.id)}`,
					{
						method: "PUT",
						headers: { "content-type": "application/json" },
						body: JSON.stringify(workspace),
					},
					this.fetchFn,
				);
			}
			return apiFetch<Workspace>(
				`/api/workspaces`,
				{
					method: "POST",
					headers: { "content-type": "application/json" },
					body: JSON.stringify(workspace),
				},
				this.fetchFn,
			);
		});
	}

	create(body: Partial<Workspace> & { id: string }): Promise<Workspace> {
		return apiFetch<Workspace>(
			`/api/workspaces`,
			{
				method: "POST",
				headers: { "content-type": "application/json" },
				body: JSON.stringify(body),
			},
			this.fetchFn,
		);
	}

	delete(id: string): Promise<{ ok: boolean; id: string }> {
		return apiFetch<{ ok: boolean; id: string }>(
			`/api/workspaces/${encodeURIComponent(id)}`,
			{ method: "DELETE" },
			this.fetchFn,
		);
	}
}

export const workspaceStore = new WorkspaceStore();
