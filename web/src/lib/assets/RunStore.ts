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
	// Per-runId in-flight chain. Each updateNotes() awaits the previous PUT for
	// the same run, then merges its `partial` onto the server-confirmed notes
	// from that prior PUT before issuing the next request. This prevents
	// lost-update races caused by stale local snapshots.
	private notesChain = new Map<string, Promise<RunNotes>>();
	// Recent payload dedup window: drop a PUT if the *same partial* (deep-equal)
	// was issued within `DEDUP_MS` for the same run. Lets the UI fire as often
	// as it wants while the store throttles duplicates.
	private lastNotesPayload = new Map<string, { json: string; at: number }>();
	private static readonly DEDUP_MS = 300;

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

	delete(
		run_id: string,
		opts: { workspace: string; session: string },
	): Promise<{ ok: boolean; run_id: string }> {
		return apiFetch<{ ok: boolean; run_id: string }>(
			`/api/workspaces/${encodeURIComponent(opts.workspace)}/sessions/${encodeURIComponent(opts.session)}/runs/${encodeURIComponent(run_id)}`,
			{ method: "DELETE" },
			this.fetchFn,
		);
	}

	// ---- Notes sidecar ----------------------------------------------------

	private notesUrl(workspace: string, session_id: string, run_id: string): string {
		return `/api/workspaces/${encodeURIComponent(workspace)}/sessions/${encodeURIComponent(session_id)}/runs/${encodeURIComponent(run_id)}/notes`;
	}

	notes(workspace: string, session_id: string, run_id: string): Promise<RunNotes> {
		return apiFetch<RunNotes>(
			this.notesUrl(workspace, session_id, run_id),
			undefined,
			this.fetchFn,
		);
	}

	updateNotes(
		workspace: string,
		session_id: string,
		run_id: string,
		partial: Partial<RunNotes>,
	): Promise<RunNotes> {
		// Dedup identical consecutive payloads within DEDUP_MS. The previous
		// in-flight chain entry already holds the latest server state, so
		// returning it is safe and gives callers the same RunNotes shape.
		const now = Date.now();
		const json = JSON.stringify(partial);
		const last = this.lastNotesPayload.get(run_id);
		const prior = this.notesChain.get(run_id);
		if (last && prior && last.json === json && now - last.at < RunStore.DEDUP_MS) {
			return prior;
		}
		this.lastNotesPayload.set(run_id, { json, at: now });

		const next: Promise<RunNotes> = (async () => {
			let base: RunNotes | null = null;
			if (prior) {
				try {
					base = await prior;
				} catch {
					base = null;
				}
			}
			// Merge user's partial onto the latest server-confirmed notes (if
			// available) so concurrent edits to disjoint fields don't clobber
			// each other.
			const body = base ? { ...base, ...partial } : partial;
			return apiFetch<RunNotes>(
				this.notesUrl(workspace, session_id, run_id),
				{
					method: "PUT",
					headers: { "content-type": "application/json" },
					body: JSON.stringify(body),
				},
				this.fetchFn,
			);
		})();
		this.notesChain.set(run_id, next);
		// Clean the chain entry once it settles so it doesn't grow unbounded.
		next.finally(() => {
			if (this.notesChain.get(run_id) === next) {
				this.notesChain.delete(run_id);
			}
		}).catch(() => {});
		return next;
	}
}

export const runStore = new RunStore();
