import type { RunEvent } from "$lib/api";
import { hammingDistance } from "$lib/cube";
import { summarizeArgs } from "$lib/format";

export const KIND_ORDER = [
	"run_start",
	"model_turn_start",
	"model_response",
	"tool_call",
	"run_end",
	"error",
];

export type EventSeverity = "ok" | "warn" | "error" | "pending";

export interface RunDigest {
	runId: string;
	index: number;
	status: string;
	toolCalls: number;
	errors: number;
	distance: number | null;
	lastTool: string | null;
	startedNs: number | null;
	endedNs: number | null;
	latestEvent: RunEvent;
}

function valueString(v: unknown): string | null {
	if (v === null || v === undefined || v === "") return null;
	if (typeof v === "string") return v;
	if (typeof v === "number" || typeof v === "boolean") return String(v);
	return null;
}

function moveCount(seq: unknown): number | null {
	if (typeof seq !== "string") return null;
	const trimmed = seq.trim();
	if (!trimmed) return 0;
	return trimmed.split(/\s+/).length;
}

function distanceLabel(facelet: unknown): string | null {
	if (typeof facelet !== "string" || facelet.length !== 54) return null;
	return `d=${hammingDistance(facelet)}`;
}

export function eventLabel(event: RunEvent): string {
	if (event.kind === "tool_call") return valueString(event.tool) ?? "tool call";
	if (event.kind === "model_turn_start") return "turn start";
	if (event.kind === "model_response") return "model response";
	if (event.kind === "provider_summary") return "provider summary";
	if (event.kind === "provider_init") return "provider init";
	if (event.kind === "run_start") return "run start";
	if (event.kind === "run_end") return "run end";
	return event.kind.replace(/_/g, " ");
}

export function eventSeverity(event: RunEvent): EventSeverity {
	if (event.error || event.ok === false) return "error";
	if (event.kind === "error") return "error";
	if (event.kind === "model_response" && event.stop_reason === "max_tokens") return "warn";
	if (
		event.kind === "tool_call" &&
		event.result === undefined &&
		event.result_state === undefined &&
		event.error === undefined
	) {
		return "pending";
	}
	return "ok";
}

export function eventColor(event: RunEvent): string {
	if (eventSeverity(event) === "error") return "var(--ev-error)";
	if (event.kind === "tool_call" && typeof event.tool === "string") {
		return `var(--tool-${event.tool.replace(/_/g, "-")}, var(--ev-tool-call))`;
	}
	if (event.kind === "run_start") return "var(--ev-run-start)";
	if (event.kind === "run_end") return "var(--ev-run-end)";
	if (event.kind === "model_response") return "var(--ev-model-response)";
	if (event.kind === "model_turn_start") return "var(--ev-model-turn)";
	return "var(--ev-tool-call)";
}

export function eventSummary(event: RunEvent, max = 88): string {
	if (event.kind === "tool_call") {
		const args = (event.args ?? {}) as Record<string, unknown>;
		if (event.tool === "apply_moves") {
			const moves = valueString(args.moves) ?? "";
			const count = moveCount(moves);
			const applied = count === null ? "" : count === 1 ? "1 move" : `${count} moves`;
			const dist = distanceLabel(event.result_state);
			const status = eventSeverity(event) === "error" ? "rejected" : "applied";
			return [moves ? `moves="${moves}"` : "moves=empty", applied, status, dist]
				.filter(Boolean)
				.join(" · ");
		}
		if (event.tool === "scramble") {
			const length = valueString(args.length);
			const seed = valueString(args.seed);
			const dist = distanceLabel(event.result_state);
			return [
				length ? `length=${length}` : null,
				seed ? `seed=${seed}` : null,
				"new state",
				dist,
			]
				.filter(Boolean)
				.join(" · ");
		}
		if (event.tool === "solve_hint") {
			const result = event.result;
			const hint =
				result && typeof result === "object" && "hint" in result
					? (result as { hint?: unknown }).hint
					: null;
			const count = moveCount(hint);
			const dist = distanceLabel(event.result_state);
			const hintLabel =
				count === null ? "hint requested" : count === 0 ? "already solved" : `${count} hint moves`;
			return [hintLabel, dist].filter(Boolean).join(" · ");
		}
		return summarizeArgs(args, max);
	}

	if (event.kind === "model_turn_start") {
		const turn = valueString(event.turn);
		return turn ? `turn=${turn}` : "";
	}

	if (event.kind === "model_response") {
		const text = valueString(event.text);
		const stop = valueString(event.stop_reason) ?? "response";
		const calls = valueString(event.tool_call_count) ?? "0";
		const input = valueString(event.in_tokens) ?? "0";
		const output = valueString(event.out_tokens) ?? "0";
		const latency = valueString(event.latency_ms);
		const meta = [
			`stop=${stop}`,
			`${calls} tools`,
			`${input}/${output} tok`,
			latency ? `${latency}ms` : null,
		]
			.filter(Boolean)
			.join(" · ");
		if (text) {
			const oneLine = text.replace(/\s+/g, " ").trim();
			const snippet = oneLine.length > max ? oneLine.slice(0, max - 1) + "…" : oneLine;
			return `“${snippet}”  ${meta}`;
		}
		return meta;
	}

	if (event.kind === "provider_summary") {
		const cost = valueString(event.total_cost_usd);
		const turns = valueString(event.num_turns);
		const input = valueString(event.in_tokens) ?? "0";
		const output = valueString(event.out_tokens) ?? "0";
		return [
			turns ? `${turns} turns` : null,
			cost ? `$${Number(cost).toFixed(4)}` : null,
			`${input}/${output} tok`,
		]
			.filter(Boolean)
			.join(" · ");
	}

	if (event.kind === "provider_init") {
		const subtype = valueString(event.subtype);
		const model = valueString(event.model);
		return [subtype, model].filter(Boolean).join(" · ");
	}

	if (event.kind === "run_end") {
		const status = valueString(event.status) ?? "ended";
		const solved = event.is_solved === true ? "solved" : event.is_solved === false ? "not solved" : null;
		const dist = distanceLabel(event.final_facelet ?? event.result_state);
		return [status, solved, dist].filter(Boolean).join(" · ");
	}

	if (event.kind === "run_start") {
		const meta = event.meta;
		if (meta && typeof meta === "object") {
			const provider = valueString((meta as Record<string, unknown>).provider);
			const model = valueString((meta as Record<string, unknown>).model);
			return [provider, model].filter(Boolean).join(" · ");
		}
		return valueString(event.run_id) ?? "";
	}

	if (event.error) return valueString(event.error) ?? "error";
	return summarizeArgs(event, max);
}

export function orderedKinds(events: RunEvent[]): string[] {
	const present = new Set(events.map((e) => e.kind));
	const ordered = KIND_ORDER.filter((kind) => present.has(kind));
	const extras = Array.from(present)
		.filter((kind) => !KIND_ORDER.includes(kind))
		.sort();
	return [...ordered, ...extras];
}

export function digestRuns(events: RunEvent[]): RunDigest[] {
	const map = new Map<string, RunDigest>();

	for (const event of events) {
		const runId = event.run_id;
		if (!runId) continue;
		let digest = map.get(runId);
		if (!digest) {
			digest = {
				runId,
				index: map.size + 1,
				status: "active",
				toolCalls: 0,
				errors: 0,
				distance: null,
				lastTool: null,
				startedNs: null,
				endedNs: null,
				latestEvent: event,
			};
			map.set(runId, digest);
		}

		digest.latestEvent = event;
		if (event.kind === "run_start") digest.startedNs = event.ts_ns;
		if (event.kind === "tool_call") {
			digest.toolCalls += 1;
			digest.lastTool = typeof event.tool === "string" ? event.tool : digest.lastTool;
		}
		if (eventSeverity(event) === "error") digest.errors += 1;
		if (typeof event.result_state === "string" && event.result_state.length === 54) {
			digest.distance = hammingDistance(event.result_state);
		}
		if (event.kind === "run_end") {
			digest.endedNs = event.ts_ns;
			digest.status = valueString(event.status) ?? "ended";
			const final = event.final_facelet;
			if (typeof final === "string" && final.length === 54) {
				digest.distance = hammingDistance(final);
			}
		}
	}

	return Array.from(map.values()).sort((a, b) => {
		const at = a.startedNs ?? a.latestEvent.ts_ns;
		const bt = b.startedNs ?? b.latestEvent.ts_ns;
		return at - bt;
	});
}
