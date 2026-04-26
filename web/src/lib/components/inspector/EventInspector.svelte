<script lang="ts">
	import type { RunEvent } from "$lib/api";
	import { eventLabel, eventSeverity, eventSummary } from "$lib/eventDigest";
	import { cn } from "$lib/utils";

	interface Props {
		event: RunEvent | null;
	}
	let { event }: Props = $props();

	function pretty(v: unknown): string {
		try {
			return JSON.stringify(v, null, 2);
		} catch {
			return String(v);
		}
	}
</script>

<div class="grid gap-3 p-3 text-xs" data-testid="event-inspector">
	{#if !event}
		<p class="text-muted-foreground">No event selected.</p>
	{:else}
		{@const sev = eventSeverity(event)}
		<div class="flex items-center gap-2">
			<span class="font-medium">{eventLabel(event)}</span>
			<span
				class={cn(
					"rounded-md border px-1.5 py-0.5 font-mono text-[10px]",
					sev === "error" ? "border-destructive text-destructive" : "text-muted-foreground"
				)}
			>{sev}</span>
		</div>
		<div class="text-muted-foreground">{eventSummary(event, 200)}</div>
		{#if typeof event.text === "string" && event.text.length > 0}
			<div data-testid="event-inspector-text">
				<div class="text-muted-foreground mb-1 uppercase tracking-wide">model text</div>
				<pre class="font-mono whitespace-pre-wrap break-words leading-relaxed">{event.text}</pre>
			</div>
		{/if}
		{#if event.args !== undefined}
			<div>
				<div class="text-muted-foreground mb-1 uppercase tracking-wide">args</div>
				<pre class="font-mono whitespace-pre-wrap break-all">{pretty(event.args)}</pre>
			</div>
		{/if}
		{#if event.result !== undefined}
			<div>
				<div class="text-muted-foreground mb-1 uppercase tracking-wide">result</div>
				<pre class="font-mono whitespace-pre-wrap break-all">{pretty(event.result)}</pre>
			</div>
		{/if}
		{#if event.error}
			<div>
				<div class="text-destructive mb-1 uppercase tracking-wide">error</div>
				<pre class="text-destructive font-mono whitespace-pre-wrap break-all">{event.error}</pre>
			</div>
		{/if}
	{/if}
</div>
