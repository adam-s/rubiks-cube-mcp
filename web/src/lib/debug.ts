/**
 * Global debug logger for the dashboard web app.
 *
 * Format: `[class.method] message {data} 1730000000000 ######`
 *
 * The trailing `######` is a visual delimiter so grep / scan over a noisy
 * console buffer can lock onto our lines. `Date.now()` epoch-ms sits at the
 * end so it's stable for diff but doesn't dominate the eye.
 *
 * To diagnose live behavior: flip `DEBUG` to `true`, rebuild (or save under
 * `npm run dev` for HMR), observe in browser devtools. Revert before shipping.
 *
 * `data` is a lazy factory — never executed when `DEBUG=false`, so even
 * expensive snapshots cost nothing in production.
 */
export const DEBUG = true;

type DataFactory = () => Record<string, unknown>;

export function log(loc: string, msg: string, data?: DataFactory): void {
	if (!DEBUG) return;
	const tail = data ? ` ${safeJson(data)}` : "";
	// eslint-disable-next-line no-console
	console.log(`[${loc}] ${msg}${tail} ${Date.now()} ######`);
}

export function logErr(loc: string, msg: string, err: unknown): void {
	if (!DEBUG) return;
	const text = err instanceof Error ? err.message : String(err);
	// eslint-disable-next-line no-console
	console.error(`[${loc}] ERR ${msg} err=${JSON.stringify(text)} ${Date.now()} ######`);
}

function safeJson(factory: DataFactory): string {
	try {
		return JSON.stringify(factory());
	} catch (e) {
		return JSON.stringify({ _error: (e as Error).message });
	}
}
