import { apiFetch, type ModelInfo } from "$lib/api";

// The runtime *driver* the harness will dispatch to. Distinct from a
// model's `family` (the YAML catalog axis): family `anthropic` runs via
// driver `claude_code` (the Claude CLI subprocess), so the dialogs need
// a mapping rather than equating the two.
export type Provider = "openai" | "claude_code" | "fake";
export const PROVIDERS: Provider[] = ["openai", "claude_code", "fake"];

const FAMILY_TO_PROVIDER: Record<string, Provider> = {
	openai: "openai",
	anthropic: "claude_code",
	fake: "fake",
};

export class ModelRegistry {
	// Module-level promise cache: /api/models is static for the process
	// lifetime, so a second caller piggy-backs on the first request.
	private cached: Promise<ModelInfo[]> | null = null;

	constructor(private fetchFn?: typeof fetch) {}

	list(): Promise<ModelInfo[]> {
		if (!this.cached) {
			this.cached = apiFetch<ModelInfo[]>(`/api/models`, undefined, this.fetchFn);
		}
		return this.cached;
	}

	/** Models whose `family` maps to the given driver. */
	async byProvider(provider: Provider): Promise<ModelInfo[]> {
		const all = await this.list();
		return all.filter((m) => FAMILY_TO_PROVIDER[m.family] === provider);
	}

	/** Driver to dispatch to for a given model id (or alias). null = unknown model. */
	providerOf(modelId: string, models: ModelInfo[]): Provider | null {
		const m = this.resolve(modelId, models);
		return m ? (FAMILY_TO_PROVIDER[m.family] ?? null) : null;
	}

	/** Resolve canonical id or any alias to the ModelInfo. Sync; uses a preloaded list. */
	resolve(modelIdOrAlias: string, models: ModelInfo[]): ModelInfo | null {
		for (const m of models) {
			if (m.id === modelIdOrAlias) return m;
			if (m.aliases.includes(modelIdOrAlias)) return m;
		}
		return null;
	}

	get(modelIdOrAlias: string): Promise<ModelInfo> {
		return this.list().then((ms) => {
			const found = this.resolve(modelIdOrAlias, ms);
			if (!found) throw new Error(`unknown model: ${modelIdOrAlias}`);
			return found;
		});
	}

	exists(modelIdOrAlias: string): Promise<boolean> {
		return this.get(modelIdOrAlias)
			.then(() => true)
			.catch(() => false);
	}

	/** Reset the in-memory cache. Tests / dev hot-reload. */
	clear(): void {
		this.cached = null;
	}
}

export const modelRegistry = new ModelRegistry();
