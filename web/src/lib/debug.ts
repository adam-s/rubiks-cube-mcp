/**
 * Global debug logger for the dashboard web app.
 *
 * Two sinks, same envelope shape as the Python side
 * (`packages/observe/src/observe/debug.py`):
 *
 *   1. Browser console — flat string for human reading:
 *      `[loc] msg {jsonData} 1730000000000 ######`
 *
 *   2. JSONL on the server, via `POST /api/_debug/log`, batched. The
 *      backend writes each entry into `$RUBIKS_DATA_DIR/debug.jsonl`
 *      with `src: "ts"`, time-ordered alongside Python lines. One tail
 *      shows both timelines.
 *
 * `DEBUG` is on by default; flip to `false` (or set `RUBIKS_DEBUG=0`
 * for the backend) before shipping. Both sinks short-circuit at the
 * top, so the lazy `data` factory never runs when the flag is off —
 * zero cost in production.
 */
export const DEBUG = true;

type DataFactory = () => Record<string, unknown>;

interface LogEntry {
	ts_ns: number;
	loc: string;
	msg: string;
	level?: "error";
	data?: unknown;
}

const FLUSH_INTERVAL_MS = 250;
const MAX_BATCH = 32;
let queue: LogEntry[] = [];
let flushTimer: ReturnType<typeof setTimeout> | null = null;

export function log(loc: string, msg: string, data?: DataFactory): void {
	if (!DEBUG) return;
	const tail = data ? ` ${safeJson(data)}` : "";
	// eslint-disable-next-line no-console
	console.log(`[${loc}] ${msg}${tail} ${Date.now()} ######`);
	enqueue({ ts_ns: nowNs(), loc, msg, data: data ? safeData(data) : undefined });
}

export function logErr(loc: string, msg: string, err: unknown): void {
	if (!DEBUG) return;
	const text = err instanceof Error ? err.message : String(err);
	// eslint-disable-next-line no-console
	console.error(`[${loc}] ERR ${msg} err=${JSON.stringify(text)} ${Date.now()} ######`);
	enqueue({
		ts_ns: nowNs(),
		loc,
		msg,
		level: "error",
		data: { err: { message: text, stack: err instanceof Error ? err.stack : undefined } },
	});
}

function enqueue(entry: LogEntry): void {
	queue.push(entry);
	if (queue.length >= MAX_BATCH) {
		void flush();
		return;
	}
	if (flushTimer === null) {
		flushTimer = setTimeout(() => void flush(), FLUSH_INTERVAL_MS);
	}
}

async function flush(): Promise<void> {
	if (flushTimer !== null) {
		clearTimeout(flushTimer);
		flushTimer = null;
	}
	if (queue.length === 0) return;
	const batch = queue;
	queue = [];
	const fetchFn: typeof fetch | undefined = (globalThis as { fetch?: typeof fetch }).fetch;
	if (typeof fetchFn !== "function") return;
	try {
		await fetchFn("/api/_debug/log", {
			method: "POST",
			headers: { "content-type": "application/json" },
			body: JSON.stringify(batch),
			// `keepalive` lets the request survive a page navigation. Limited
			// to 64 KiB per the spec, so cap our batch size accordingly.
			keepalive: true,
		});
	} catch {
		// Telemetry must never affect the app. Drop the batch silently.
	}
}

// Flush in-flight queue on tab unload so end-of-session clicks/errors
// aren't lost. `keepalive` above keeps the in-flight request running.
if (typeof globalThis !== "undefined" && "addEventListener" in globalThis) {
	(globalThis as unknown as Window).addEventListener?.("beforeunload", () => void flush());
}

function nowNs(): number {
	// performance.timeOrigin + performance.now() gives sub-ms precision but
	// the same epoch as Date.now(). Fall back if performance is missing.
	const perf = (globalThis as { performance?: { timeOrigin?: number; now?: () => number } }).performance;
	if (perf?.timeOrigin !== undefined && perf.now) {
		return Math.round((perf.timeOrigin + perf.now()) * 1e6);
	}
	return Date.now() * 1e6;
}

function safeJson(factory: DataFactory): string {
	try {
		return JSON.stringify(factory());
	} catch (e) {
		return JSON.stringify({ _error: (e as Error).message });
	}
}

function safeData(factory: DataFactory): unknown {
	try {
		return factory();
	} catch (e) {
		return { _error: (e as Error).message };
	}
}

// Test-only — clears the queue and any pending flush. Keeps the public
// surface honest (no internal-state leaks beyond this).
export function _resetForTests(): void {
	queue = [];
	if (flushTimer !== null) {
		clearTimeout(flushTimer);
		flushTimer = null;
	}
}
