<script lang="ts">
	import type { RunEvent } from "$lib/api";
	import { eventLabel, eventSeverity, eventSummary } from "$lib/eventDigest";
	import { ui } from "$lib/stores/ui.svelte";
	import { SOLVED } from "$lib/cube";
	import CubeNet from "$lib/components/cube/CubeNet.svelte";

	interface Props {
		event: RunEvent | null;
		events?: RunEvent[];
	}
	let { event, events = [] }: Props = $props();

	function pretty(v: unknown): string {
		try { return JSON.stringify(v, null, 2); } catch { return String(v); }
	}

	const facelet = $derived.by(() => {
		const e = event;
		if (!e) return null;
		const f = (e as unknown as { result_state?: unknown }).result_state;
		return typeof f === "string" && f.length === 54 ? f : null;
	});

	// "Before" facelet = the most recent tool_call.result_state strictly
	// PRECEDING this event, or SOLVED if this event is the first state-
	// producing call. Lets the inspector render a side-by-side mini-cube
	// diff so the human SEES what the move did, not just the JSON.
	const beforeFacelet = $derived.by(() => {
		const e = event;
		if (!e || !facelet) return null;
		let last: string | null = null;
		for (const x of events) {
			if (x === e) break;
			if (typeof x.ts_ns === "number" && typeof e.ts_ns === "number" && x.ts_ns >= e.ts_ns) break;
			if (x.kind === "tool_call" && typeof x.result_state === "string" && x.result_state.length === 54) {
				last = x.result_state;
			}
		}
		return last ?? SOLVED;
	});

	const stateChanged = $derived(beforeFacelet !== null && facelet !== null && beforeFacelet !== facelet);
	const eventFacts = $derived.by(() => {
		const e = event;
		if (!e) return null;
		const runStart = events[0]?.ts_ns;
		const rel = typeof e.ts_ns === "number" && typeof runStart === "number"
			? `T+${Math.max(0, (e.ts_ns - runStart) / 1e9).toFixed(3)}s`
			: "—";
		return {
			kind: e.kind,
			time: rel,
			severity: eventSeverity(e),
		};
	});

	function onJumpToTime() {
		if (event && typeof event.ts_ns === "number") ui.currentT = event.ts_ns;
	}
	async function onCopyFacelet() {
		if (facelet) {
			try { await navigator.clipboard?.writeText?.(facelet); } catch { /* ignore */ }
		}
	}
</script>

<div class="dash-ins" data-testid="event-inspector">
	{#if !event}
		<p class="muted">No event selected.</p>
	{:else}
		{@const sev = eventSeverity(event)}
		<div class="head">
			<span class="lbl">EVENT</span>
			<span class="evname">{eventLabel(event)}</span>
			<span class="sev" data-sev={sev}>{sev}</span>
		</div>
		<div class="summary">{eventSummary(event, 200)}</div>
		{#if eventFacts}
			<dl class="grid" data-testid="event-facts">
				<dt>kind</dt><dd>{eventFacts.kind}</dd>
				<dt>time</dt><dd>{eventFacts.time}</dd>
				<dt>severity</dt><dd data-sev={eventFacts.severity}>{eventFacts.severity}</dd>
			</dl>
		{/if}

		{#if stateChanged && beforeFacelet && facelet}
			<div class="cube-diff" data-testid="event-cube-diff">
				<div class="diff-col">
					<div class="diff-lbl">before</div>
					<div class="mini-net"><CubeNet facelet={beforeFacelet} /></div>
				</div>
				<div class="diff-arrow" aria-hidden="true">→</div>
				<div class="diff-col">
					<div class="diff-lbl">after</div>
					<div class="mini-net"><CubeNet facelet={facelet} /></div>
				</div>
			</div>
		{/if}

		{#if typeof event.text === "string" && event.text.length > 0}
			{@const chunks = (event as unknown as { text_chunks?: unknown }).text_chunks}
			{@const chunkCount = Array.isArray(chunks) ? chunks.length : 0}
			<div data-testid="event-inspector-text">
				<div class="block-lbl">
					<span>model text</span>
					{#if chunkCount > 1}
						<!-- Streaming-replay badge: lets the user know the
						     response arrived in N chunks rather than as one
						     final blob. The chunks themselves are stored
						     in the JSONL (text_chunks); a future "play
						     stream" toggle can replay them chunk-by-chunk
						     for the live-feel experience. -->
						<span
							class="stream-badge"
							title="Response streamed in {chunkCount} chunks"
							data-testid="event-inspector-stream-badge"
						>· streamed in {chunkCount} chunks</span>
					{/if}
					<span class="text-meta" title="Character count">· {event.text.length} chars</span>
				</div>
				<pre class="mono">{event.text}</pre>
			</div>
		{/if}
		{#if event.args !== undefined}
			<div>
				<div class="block-lbl">args</div>
				<pre class="mono">{pretty(event.args)}</pre>
			</div>
		{/if}
		{#if event.result !== undefined}
			<div>
				<div class="block-lbl">result</div>
				<pre class="mono">{pretty(event.result)}</pre>
			</div>
		{/if}
		{#if event.error}
			<div>
				<div class="block-lbl err">error</div>
				<pre class="mono err">{event.error}</pre>
			</div>
		{/if}

		<div class="actions" data-testid="event-actions">
			<div class="action-group utility" aria-label="Event utility actions">
				<button type="button" class="act" onclick={onJumpToTime} data-testid="event-act-jump">Jump to time</button>
				{#if facelet}
					<button type="button" class="act" onclick={onCopyFacelet} data-testid="event-act-copy-facelet">Copy facelet</button>
				{/if}
			</div>
		</div>
	{/if}
</div>

<style>
	.cube-diff {
		display: grid;
		grid-template-columns: 1fr 14px 1fr;
		gap: 6px;
		align-items: stretch;
		margin: 6px 0 4px;
		padding: 6px 8px;
		background: var(--surface-2);
		border: 1px solid var(--border-soft);
		border-radius: 3px;
	}
	.diff-col { display: flex; flex-direction: column; gap: 4px; min-width: 0; }
	.diff-lbl {
		font-family: "JetBrains Mono", ui-monospace, monospace;
		font-size: 9px; letter-spacing: 0.04em;
		color: var(--text-muted); text-transform: uppercase;
	}
	.mini-net :global(svg) { width: 100%; height: auto; max-height: 90px; display: block; }
	.diff-arrow {
		display: flex; align-items: center; justify-content: center;
		font-size: 12px; color: var(--text-muted);
	}
	/* All event-facts styling lives in the global `.dash-ins .grid`
	   skeleton (app.css) — including the data-sev coloring on dd cells. */
	.stream-badge {
		font-family: var(--font-mono);
		font-size: 10px;
		color: var(--accent, var(--text-secondary));
		font-weight: 500;
		margin-left: 4px;
	}
	.text-meta {
		font-family: var(--font-mono);
		font-size: 10px;
		color: var(--text-muted);
		margin-left: 4px;
	}
</style>
