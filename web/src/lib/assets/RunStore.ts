import {
	apiFetch,
	type ActiveRunMeta,
	type LaunchResult,
	type LaunchSpec,
	type RecentRun,
	type RunDetail,
	type RunNotes,
	type RunSummary,
	type RunSummaryDetail,
} from "$lib/api";

export class RunStore {
	constructor(private fetchFn?: typeof fetch) {}

	list(opts: { workspace: string; session: string }): Promise<RunSummary[]> {
		return apiFetch<RunSummary[]>(
			`/api/workspaces/${encodeURIComponent(opts.workspace)}/sessions/${encodeURIComponent(opts.session)}/runs`,
			undefined,
			this.fetchFn,
		);
	}

	get(
		run_id: string,
		opts: { workspace: string; session: string },
	): Promise<RunDetail> {
		return apiFetch<RunDetail>(
			`/api/workspaces/${encodeURIComponent(opts.workspace)}/sessions/${encodeURIComponent(opts.session)}/runs/${encodeURIComponent(run_id)}`,
			undefined,
			this.fetchFn,
		);
	}

	summary(
		run_id: string,
		opts: { workspace: string; session: string },
	): Promise<RunSummaryDetail> {
		return apiFetch<RunSummaryDetail>(
			`/api/workspaces/${encodeURIComponent(opts.workspace)}/sessions/${encodeURIComponent(opts.session)}/runs/${encodeURIComponent(run_id)}/summary`,
			undefined,
			this.fetchFn,
		);
	}

	exists(
		run_id: string,
		opts: { workspace: string; session: string },
	): Promise<boolean> {
		return this.get(run_id, opts)
			.then(() => true)
			.catch((e) => {
				if ((e as { status?: number }).status === 404) return false;
				throw e;
			});
	}

	put(): Promise<never> {
		return Promise.reject(new Error("RunStore.put not implemented (use launch)"));
	}

	delete(): Promise<void> {
		return Promise.reject(new Error("RunStore.delete not implemented"));
	}

	// ---- Run-id-scoped operations -----------------------------------------

	recent(workspace: string, limit = 50): Promise<RecentRun[]> {
		return apiFetch<RecentRun[]>(
			`/api/workspaces/${encodeURIComponent(workspace)}/runs/recent?limit=${limit}`,
			undefined,
			this.fetchFn,
		);
	}

	active(): Promise<ActiveRunMeta[]> {
		return apiFetch<ActiveRunMeta[]>(`/api/runs/active`, undefined, this.fetchFn);
	}

	launch(_workspace: string, spec: LaunchSpec): Promise<LaunchResult[]> {
		return apiFetch<LaunchResult[]>(
			`/api/workspaces/${encodeURIComponent(spec.workspace)}/runs`,
			{
				method: "POST",
				headers: { "content-type": "application/json" },
				body: JSON.stringify(spec),
			},
			this.fetchFn,
		);
	}

	cancel(run_id: string): Promise<{ cancelled: number; run_id: string }> {
		return apiFetch<{ cancelled: number; run_id: string }>(
			`/api/runs/${encodeURIComponent(run_id)}/cancel`,
			{ method: "POST" },
			this.fetchFn,
		);
	}

	// ---- Notes sidecar ----------------------------------------------------

	notes(run_id: string): Promise<RunNotes> {
		return apiFetch<RunNotes>(
			`/api/runs/${encodeURIComponent(run_id)}/notes`,
			undefined,
			this.fetchFn,
		);
	}

	updateNotes(run_id: string, partial: Partial<RunNotes>): Promise<RunNotes> {
		return apiFetch<RunNotes>(
			`/api/runs/${encodeURIComponent(run_id)}/notes`,
			{
				method: "PUT",
				headers: { "content-type": "application/json" },
				body: JSON.stringify(partial),
			},
			this.fetchFn,
		);
	}
}

export const runStore = new RunStore();
