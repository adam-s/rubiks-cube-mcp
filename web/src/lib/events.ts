import type { RunEvent } from "./api";

export function eventKey(e: RunEvent): string {
	return `${e.run_id ?? ""}-${e.ts_ns}-${e.kind}`;
}
