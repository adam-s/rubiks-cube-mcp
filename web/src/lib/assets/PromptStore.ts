import {
	apiFetch,
	type CoachPromptListItem,
	type Prompt,
	type PromptListItem,
	type TargetPromptListItem,
} from "$lib/api";
import { dedupe } from "./dedup";

// Mint payload for the kind-specific POST endpoints. Both schemas
// match server-side `CoachPromptCreate` / `TargetPromptCreate`. `body`
// is optional — coach mint defaults to the orchestrator's fallback
// system prompt; target mint defaults to empty.
export interface KindPromptCreate {
	name: string;
	body?: string;
}

export interface PromptPutBody {
	id?: string;
	name?: string;
	body: string;
	variables?: string[];
}

export class PromptStore {
	// Two dedupers: one keyed on workspace (for list), one on prompt id
	// (for get). PromptDetail and PromptInspector both read get(prompt_id)
	// when focusing the same prompt — without dedup that's two parallel
	// requests for identical data.
	private listDedup = dedupe<PromptListItem[]>();
	private listTargetsDedup = dedupe<TargetPromptListItem[]>();
	private listCoachesDedup = dedupe<CoachPromptListItem[]>();
	private getDedup = dedupe<Prompt>();

	constructor(private fetchFn?: typeof fetch) {}

	list(opts: { workspace: string }): Promise<PromptListItem[]> {
		return this.listDedup.run(opts.workspace, () =>
			apiFetch<PromptListItem[]>(
				`/api/workspaces/${encodeURIComponent(opts.workspace)}/prompts`,
				undefined,
				this.fetchFn,
			),
		);
	}

	// Typed list endpoints. Each returns ONLY prompts of its kind plus
	// the divergent stats column for that kind. See api.py:
	// api_list_coach_prompts / api_list_target_prompts.
	listCoaches(opts: { workspace: string }): Promise<CoachPromptListItem[]> {
		return this.listCoachesDedup.run(opts.workspace, () =>
			apiFetch<CoachPromptListItem[]>(
				`/api/workspaces/${encodeURIComponent(opts.workspace)}/coach-prompts`,
				undefined,
				this.fetchFn,
			),
		);
	}

	listTargets(opts: { workspace: string }): Promise<TargetPromptListItem[]> {
		return this.listTargetsDedup.run(opts.workspace, () =>
			apiFetch<TargetPromptListItem[]>(
				`/api/workspaces/${encodeURIComponent(opts.workspace)}/target-prompts`,
				undefined,
				this.fetchFn,
			),
		);
	}

	mintCoach(opts: { workspace: string; create: KindPromptCreate }): Promise<Prompt> {
		return apiFetch<Prompt>(
			`/api/workspaces/${encodeURIComponent(opts.workspace)}/coach-prompts`,
			{
				method: "POST",
				headers: { "content-type": "application/json" },
				body: JSON.stringify(opts.create),
			},
			this.fetchFn,
		);
	}

	mintTarget(opts: { workspace: string; create: KindPromptCreate }): Promise<Prompt> {
		return apiFetch<Prompt>(
			`/api/workspaces/${encodeURIComponent(opts.workspace)}/target-prompts`,
			{
				method: "POST",
				headers: { "content-type": "application/json" },
				body: JSON.stringify(opts.create),
			},
			this.fetchFn,
		);
	}

	get(prompt_id: string, opts: { workspace: string }): Promise<Prompt> {
		return this.getDedup.run(`${opts.workspace}::${prompt_id}`, () =>
			apiFetch<Prompt>(
				`/api/workspaces/${encodeURIComponent(opts.workspace)}/prompts/${encodeURIComponent(prompt_id)}`,
				undefined,
				this.fetchFn,
			),
		);
	}

	put(payload: { workspace: string; prompt: PromptPutBody }): Promise<Prompt> {
		return apiFetch<Prompt>(
			`/api/workspaces/${encodeURIComponent(payload.workspace)}/prompts`,
			{
				method: "POST",
				headers: { "content-type": "application/json" },
				body: JSON.stringify(payload.prompt),
			},
			this.fetchFn,
		);
	}

	exists(prompt_id: string, opts: { workspace: string }): Promise<boolean> {
		return this.get(prompt_id, opts)
			.then(() => true)
			.catch((e) => {
				if ((e as { status?: number }).status === 404) return false;
				throw e;
			});
	}

	delete(prompt_id: string, opts: { workspace: string }): Promise<{ ok: boolean; id: string }> {
		return apiFetch<{ ok: boolean; id: string }>(
			`/api/workspaces/${encodeURIComponent(opts.workspace)}/prompts/${encodeURIComponent(prompt_id)}`,
			{ method: "DELETE" },
			this.fetchFn,
		);
	}
}

export const promptStore = new PromptStore();
