export function timeago(ts_ns: number, now_ms: number = Date.now()): string {
	if (!ts_ns) return "";
	const ts_ms = ts_ns / 1e6;
	const diff = Math.max(0, now_ms - ts_ms);
	const sec = Math.floor(diff / 1000);
	if (sec < 1) return "just now";
	if (sec < 60) return `${sec}s ago`;
	const min = Math.floor(sec / 60);
	if (min < 60) return `${min}m ago`;
	const hr = Math.floor(min / 60);
	if (hr < 24) return `${hr}h ago`;
	const day = Math.floor(hr / 24);
	return `${day}d ago`;
}

export function summarizeArgs(args: unknown, max = 60): string {
	if (args === null || args === undefined) return "";
	if (typeof args === "string") return truncate(args, max);
	if (typeof args !== "object") return truncate(String(args), max);
	const parts: string[] = [];
	for (const [k, v] of Object.entries(args as Record<string, unknown>)) {
		let val: string;
		if (typeof v === "string") val = `"${v}"`;
		else if (typeof v === "object" && v !== null) val = Array.isArray(v) ? `[${v.length}]` : "{…}";
		else val = String(v);
		parts.push(`${k}=${val}`);
	}
	return truncate(parts.join(", "), max);
}

function truncate(s: string, max: number): string {
	if (s.length <= max) return s;
	return s.slice(0, max - 1) + "…";
}
