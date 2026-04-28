import { apiFetch, type Prompt, type PromptListItem } from "$lib/api";
import { dedupe } from "./dedup";

export interface PromptPutBody {
	id?: string;
	name?: string;
	body: string;
	tags?: string[];
	variables?: string[];
}

export class PromptStore {
	// Two dedupers: one keyed on workspace (for list), one on prompt id
	// (for get). PromptDetail and PromptInspector both read get(prompt_id)
	// when focusing the same prompt — without dedup that's two parallel
	// requests for identical data.
	private listDedup = dedupe<PromptListItem[]>();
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
