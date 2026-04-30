// HTTP wrapper for `/api/loops` and `/api/workspaces/{ws}/loops` —
// mirrors the asset-store pattern (stateless I/O, no in-memory cache).
// Routes go through services; the kill-switch endpoints return inside
// ~6s so they remain reachable when the rest of the dashboard is wedged.

import {
	apiFetch,
	type ActiveLoopMeta,
	type EvolutionLoop,
	type LoopStartRequest,
	type StopAllResult,
} from "$lib/api";

export class EvolutionStore {
	constructor(private fetchFn?: typeof fetch) {}

	list(workspace: string): Promise<EvolutionLoop[]> {
		return apiFetch<EvolutionLoop[]>(
			`/api/workspaces/${encodeURIComponent(workspace)}/loops`,
			undefined,
			this.fetchFn,
		);
	}

	get(workspace: string, loop_id: string): Promise<EvolutionLoop> {
		return apiFetch<EvolutionLoop>(
			`/api/workspaces/${encodeURIComponent(workspace)}/loops/${encodeURIComponent(loop_id)}`,
			undefined,
			this.fetchFn,
		);
	}

	// Cross-workspace: every running loop. Used by EmergencyStopButton
	// + SpendChip on mount and after a hard refresh, so the kill switch
	// is visible before any WS event arrives.
	active(): Promise<ActiveLoopMeta[]> {
		return apiFetch<ActiveLoopMeta[]>(
			`/api/loops/active`,
			undefined,
			this.fetchFn,
		);
	}

	start(workspace: string, body: LoopStartRequest): Promise<EvolutionLoop> {
		return apiFetch<EvolutionLoop>(
			`/api/workspaces/${encodeURIComponent(workspace)}/loops`,
			{
				method: "POST",
				headers: { "content-type": "application/json" },
				body: JSON.stringify(body),
			},
			this.fetchFn,
		);
	}

	cancel(workspace: string, loop_id: string): Promise<StopAllResult> {
		return apiFetch<StopAllResult>(
			`/api/workspaces/${encodeURIComponent(workspace)}/loops/${encodeURIComponent(loop_id)}`,
			{ method: "DELETE" },
			this.fetchFn,
		);
	}

	stopAllWorkspace(workspace: string): Promise<StopAllResult> {
		return apiFetch<StopAllResult>(
			`/api/workspaces/${encodeURIComponent(workspace)}/loops/stop_all`,
			{ method: "POST" },
			this.fetchFn,
		);
	}

	// **Emergency.** Stops every running loop in every workspace.
	// Returns inside ~6s; whatever didn't terminate is in `orphaned`.
	stopAllGlobal(): Promise<StopAllResult> {
		return apiFetch<StopAllResult>(
			`/api/loops/stop_all`,
			{ method: "POST" },
			this.fetchFn,
		);
	}
}

export const evolutionStore = new EvolutionStore();
