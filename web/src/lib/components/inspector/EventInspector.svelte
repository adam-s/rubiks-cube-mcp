<script lang="ts">
	import type { RunEvent } from "$lib/api";
	import { eventLabel, eventSeverity, eventSummary } from "$lib/eventDigest";
	import { ui } from "$lib/stores/ui.svelte";

	interface Props {
		event: RunEvent | null;
	}
	let { event }: Props = $props();

	function pretty(v: unknown): string {
		try { return JSON.stringify(v, null, 2); } catch { return String(v); }
	}

	const facelet = $derived.by(() => {
		const e = event;
		if (!e) return null;
		const f = (e as unknown as { result_state?: unknown }).result_state;
		return typeof f === "string" && f.length === 54 ? f : null;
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
