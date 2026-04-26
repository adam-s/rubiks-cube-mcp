import { apiFetch, type ModelInfo } from "$lib/api";

export class ModelRegistry {
	constructor(private fetchFn?: typeof fetch) {}

	list(): Promise<ModelInfo[]> {
		return apiFetch<ModelInfo[]>(`/api/models`, undefined, this.fetchFn);
	}

	get(model: string): Promise<ModelInfo> {
		return this.list().then((ms) => {
			const found = ms.find((m) => m.model === model);
			if (!found) throw new Error(`unknown model: ${model}`);
			return found;
		});
	}

	exists(model: string): Promise<boolean> {
		return this.get(model)
			.then(() => true)
			.catch(() => false);
	}

	put(): Promise<never> {
		return Promise.reject(new Error("ModelRegistry is read-only"));
	}

	delete(): Promise<never> {
		return Promise.reject(new Error("ModelRegistry is read-only"));
	}
}

export const modelRegistry = new ModelRegistry();
