/**
 * Typed invalidation counters — Phase 7 replacement for `ui.reloadVersion`.
 *
 * Each counter is a Svelte runes-state value that consumers can subscribe to
 * via `$derived`. Bumping a specific counter only re-fires the consumers
 * subscribed to that counter, instead of every list in the app re-fetching
 * on every CRUD broadcast (which is what `reloadVersion` did).
 *
 * Usage on the consumer side:
 *
 *   $effect(() => {
 *     invalidate.prompts.get(workspace);  // tracks the per-workspace counter
 *     promptStore.list({ workspace }).then(...);
 *   });
 *
 * Usage on the mutator / WS side:
 *
 *   invalidate.prompts.bump(workspace);
 *   invalidate.runs.bump(workspace);
 *   invalidate.notes.bump(runId);
 *
 * The "all" channel is the safety net for events where we don't know what
 * to bump (server epoch change, generic resync). Treat it as an escape hatch.
 */

interface Counter {
	readonly value: number;
	bump(): void;
}

interface KeyedCounter {
	get(key: string): number;
	bump(key: string): void;
	bumpAll(): void;
}

function createCounter(): Counter {
	let v = $state(0);
	return {
		get value() {
			return v;
		},
		bump() {
			v += 1;
		},
	};
}

function createKeyedCounter(): KeyedCounter {
	const counters = $state<Record<string, number>>({});
	let allBump = $state(0);
	return {
		get(key: string): number {
			// Mix the all-bump counter so a `bumpAll()` re-fires every keyed
			// subscriber. Reads as a normal number to consumers.
			return (counters[key] ?? 0) + allBump;
		},
		bump(key: string) {
			counters[key] = (counters[key] ?? 0) + 1;
		},
		bumpAll() {
			allBump += 1;
		},
	};
}

export const invalidate = {
	workspaces: createCounter(),
	prompts: createKeyedCounter(),
	agents: createKeyedCounter(),
	runs: createKeyedCounter(),
	notes: createKeyedCounter(),

	/** Bump every counter — used on WS resync / epoch change. */
	all() {
		this.workspaces.bump();
		this.prompts.bumpAll();
		this.agents.bumpAll();
		this.runs.bumpAll();
		this.notes.bumpAll();
	},
};

export type Invalidator = typeof invalidate;
