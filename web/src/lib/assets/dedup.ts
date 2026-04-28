// In-flight request dedup — collapses simultaneous identical reads
// into a single network round-trip.
//
// Why: TopBar and Sidebar both call workspaceStore.list() on mount (and
// again after every reloadVersion bump). Without dedup, two near-
// simultaneous reads issue two separate network round-trips for
// identical data — the journey-launch-walk trace counted 10 GET
// /api/workspaces in a 60-second flow, mostly in tight pairs/triples
// fired within 1–3ms of each other.
//
// Note: this is in-flight only — no TTL cache. A TTL was tempting (back-
// to-back calls within ~200 ms reuse the result) but it introduced
// staleness on the realtime-broadcast path: a WS-driven refetch could
// land within the TTL window and get the pre-CRUD cached value. The
// in-flight collapse alone is enough to fix the cold-load fan-out.

export function dedupe<T>() {
	const inflight = new Map<string, Promise<T>>();

	return {
		run(key: string, fetcher: () => Promise<T>): Promise<T> {
			const existing = inflight.get(key);
			if (existing) return existing;
			const p = fetcher().then(
				(v) => { inflight.delete(key); return v; },
				(e) => { inflight.delete(key); throw e; },
			);
			inflight.set(key, p);
			return p;
		},
	};
}
