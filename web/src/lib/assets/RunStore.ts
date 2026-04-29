import {
	apiFetch,
	ApiError,
	type ActiveRunMeta,
	type LaunchResult,
	type LaunchSpec,
	type RecentRun,
	type RunDetail,
	type RunNotes,
	type RunSummary,
	type RunSummaryDetail,
} from "$lib/api";

// Backend's NotesScalarsUpdate has defaults for every field, so a PUT
// with a partial body clobbers the absent ones. The fix at the API
// layer would be to make the schema PATCH-style (Optional, "absent =
// don't change"); the lighter fix is to require callers to provide
// the full triple here. Callers who want to "just change tags" must
// thread the current `label` and `score` through too — which is fine
// because every call site already has them in component state.
interface NotesScalars {
	label: string;
	tags: string[];
	score: number | null;
}

interface CommentInput {
	ts_ns: number;
	author: string;
	body: string;
}

export class RunStore {
	// Per-runId in-flight chain for scalar PUTs. Each updateScalars() awaits
	// the previous PUT for the same run, then issues the next request with
	// the latest server-confirmed updated_ns as If-Match. This prevents
	// lost-update races caused by stale local snapshots.
	private notesChain = new Map<string, Promise<RunNotes>>();
	// Last-seen updated_ns per run, used as the If-Match ETag on the next
	// scalar PUT. Updated on every successful read, PUT, append, or delete.
	private lastUpdatedNs = new Map<string, number>();
	// Recent payload dedup window: drop a PUT if the *same partial* (deep-equal)
	// was issued within `DEDUP_MS` for the same run.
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

	private rememberEtag(run_id: string, n: RunNotes): RunNotes {
		this.lastUpdatedNs.set(run_id, n.updated_ns);
		return n;
	}

	notes(workspace: string, session_id: string, run_id: string): Promise<RunNotes> {
		return apiFetch<RunNotes>(
			this.notesUrl(workspace, session_id, run_id),
			undefined,
			this.fetchFn,
		).then((n) => this.rememberEtag(run_id, n));
	}

	/**
	 * Scalar PUT: replace label/tags/score atomically. Sends `If-Match`
	 * with the last-seen updated_ns. On 412, parses the server's current
	 * notes from the response detail, refreshes the ETag, and retries
	 * once. A second 412 propagates as ApiError to the caller.
	 */
	updateScalars(
		workspace: string,
		session_id: string,
		run_id: string,
		partial: NotesScalars,
	): Promise<RunNotes> {
		const now = Date.now();
		const json = JSON.stringify(partial);
		const last = this.lastNotesPayload.get(run_id);
		const prior = this.notesChain.get(run_id);
		if (last && prior && last.json === json && now - last.at < RunStore.DEDUP_MS) {
			return prior;
		}
		this.lastNotesPayload.set(run_id, { json, at: now });

		const url = this.notesUrl(workspace, session_id, run_id);
		const next: Promise<RunNotes> = (async () => {
			if (prior) {
				try {
					await prior;
				} catch {
					/* ignore — chain just sequences requests */
				}
			}
			const sendOnce = (etag: number | undefined) =>
				apiFetch<RunNotes>(
					url,
					{
						method: "PUT",
						headers: {
							"content-type": "application/json",
							...(etag !== undefined ? { "If-Match": String(etag) } : {}),
						},
						body: json,
					},
					this.fetchFn,
				);

			try {
				const written = await sendOnce(this.lastUpdatedNs.get(run_id));
				return this.rememberEtag(run_id, written);
			} catch (e) {
				if (!(e instanceof ApiError) || e.status !== 412) throw e;
				// 412 detail = { current_updated_ns, notes }. Refresh ETag and
				// retry once with the same partial.
				const detail = parse412Detail(e.body);
				if (detail) {
					this.lastUpdatedNs.set(run_id, detail.current_updated_ns);
				} else {
					// Couldn't parse — fall back to a fresh GET to recover ETag.
					await this.notes(workspace, session_id, run_id);
				}
				const written = await sendOnce(this.lastUpdatedNs.get(run_id));
				return this.rememberEtag(run_id, written);
			}
		})();
		this.notesChain.set(run_id, next);
		next.finally(() => {
			if (this.notesChain.get(run_id) === next) {
				this.notesChain.delete(run_id);
			}
		}).catch(() => {});
		return next;
	}

	/**
	 * Append a single comment. Concurrent appends from two clients both
	 * land — that's the design fix for the full-document last-writer-wins
	 * problem. No ETag.
	 */
	appendComment(
		workspace: string,
		session_id: string,
		run_id: string,
		comment: CommentInput,
	): Promise<RunNotes> {
		return apiFetch<RunNotes>(
			`${this.notesUrl(workspace, session_id, run_id)}/comments`,
			{
				method: "POST",
				headers: { "content-type": "application/json" },
				body: JSON.stringify(comment),
			},
			this.fetchFn,
		).then((n) => this.rememberEtag(run_id, n));
	}

	/**
	 * Remove a comment by ts_ns. No-op server-side if no match.
	 */
	deleteComment(
		workspace: string,
		session_id: string,
		run_id: string,
		ts_ns: number,
	): Promise<RunNotes> {
		return apiFetch<RunNotes>(
			`${this.notesUrl(workspace, session_id, run_id)}/comments/${encodeURIComponent(String(ts_ns))}`,
			{ method: "DELETE" },
			this.fetchFn,
		).then((n) => this.rememberEtag(run_id, n));
	}
}

function parse412Detail(
	body: string,
): { current_updated_ns: number; notes: RunNotes } | null {
	try {
		const parsed = JSON.parse(body) as { detail?: unknown };
		const d = parsed?.detail as
			| { current_updated_ns?: unknown; notes?: unknown }
			| undefined;
		if (
			d &&
			typeof d.current_updated_ns === "number" &&
			d.notes &&
			typeof d.notes === "object"
		) {
			return {
				current_updated_ns: d.current_updated_ns,
				notes: d.notes as RunNotes,
			};
		}
	} catch {
		/* unparseable */
	}
	return null;
}

export const runStore = new RunStore();
