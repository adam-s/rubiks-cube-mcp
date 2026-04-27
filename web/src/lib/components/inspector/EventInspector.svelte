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

	// Per-face "correct pieces" count (0-9 per face) against the SOLVED
	// reference. Faces are stored U/R/F/D/L/B in the standard 9-stride
	// layout — index k is in face floor(k/9). Correct = facelet[k] === SOLVED[k].
	function perFaceCorrect(f: string): { faces: { letter: string; correct: number }[]; total: number } {
		const faces: { letter: string; correct: number }[] = [];
		const letters = ["U", "R", "F", "D", "L", "B"];
		let total = 0;
		for (let i = 0; i < 6; i++) {
			let c = 0;
			for (let k = 0; k < 9; k++) {
				if (f[i * 9 + k] === SOLVED[i * 9 + k]) c++;
			}
			faces.push({ letter: letters[i], correct: c });
			total += c;
		}
		return { faces, total };
	}

	const beforeStats = $derived(beforeFacelet ? perFaceCorrect(beforeFacelet) : null);
	const afterStats = $derived(facelet ? perFaceCorrect(facelet) : null);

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

		{#if stateChanged && beforeFacelet && facelet && beforeStats && afterStats}
			<div class="cube-diff" data-testid="event-cube-diff">
				<div class="diff-col">
					<div class="diff-lbl">before</div>
					<div class="mini-net"><CubeNet facelet={beforeFacelet} /></div>
					<div class="diff-stats">
						{#each beforeStats.faces as f (f.letter)}<span class="face-stat" class:full={f.correct === 9}>{f.letter}<b>{f.correct}</b></span>{/each}
					</div>
				</div>
				<div class="diff-arrow" aria-hidden="true">→</div>
				<div class="diff-col">
					<div class="diff-lbl">after</div>
					<div class="mini-net"><CubeNet facelet={facelet} /></div>
					<div class="diff-stats">
						{#each afterStats.faces as f (f.letter)}<span class="face-stat" class:full={f.correct === 9}>{f.letter}<b>{f.correct}</b></span>{/each}
					</div>
				</div>
			</div>
		{/if}

		{#if typeof event.text === "string" && event.text.length > 0}
			<div data-testid="event-inspector-text">
				<div class="block-lbl">model text</div>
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
			<button type="button" class="act" onclick={onJumpToTime} data-testid="event-act-jump">Jump to time</button>
			{#if facelet}
				<button type="button" class="act" onclick={onCopyFacelet} data-testid="event-act-copy-facelet">Copy facelet</button>
			{/if}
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
	.diff-stats {
		display: grid;
		grid-template-columns: repeat(6, 1fr);
		gap: 2px;
		font-family: "JetBrains Mono", ui-monospace, monospace;
		font-size: 9.5px;
	}
	.face-stat {
		display: inline-flex; align-items: baseline; justify-content: center;
		gap: 2px;
		padding: 1px 0;
		color: var(--text-muted);
		background: var(--surface-1);
		border-radius: 2px;
	}
	.face-stat b { color: var(--text-secondary); font-weight: 500; }
	.face-stat.full b { color: var(--status-ok); }
</style>
