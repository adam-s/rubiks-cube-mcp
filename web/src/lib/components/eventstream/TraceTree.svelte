<script lang="ts">
	import type { RunEvent } from "$lib/api";
	import { ChevronDown, ChevronRight } from "lucide-svelte";
	import { eventKey } from "$lib/events";
	import { eventLabel, eventSummary, eventSeverity } from "$lib/eventDigest";
	import { ui } from "$lib/stores/ui.svelte";

	interface Props {
		events: RunEvent[];
	}
	let { events }: Props = $props();

	type Group =
		| { kind: "header"; ev: RunEvent; key: string }
		| { kind: "turn"; parent: RunEvent; parentKey: string; children: { ev: RunEvent; key: string }[] }
		| { kind: "footer"; ev: RunEvent; key: string };

	const groups = $derived.by<Group[]>(() => {
		const out: Group[] = [];
		let current: { parent: RunEvent; parentKey: string; children: { ev: RunEvent; key: string }[] } | null = null;
		for (const e of events) {
			const k = eventKey(e);
			if (e.kind === "run_start" || e.kind === "provider_init") {
				if (current) { out.push({ kind: "turn", ...current }); current = null; }
				out.push({ kind: "header", ev: e, key: k });
				continue;
			}
			if (e.kind === "run_end" || e.kind === "provider_summary") {
				if (current) { out.push({ kind: "turn", ...current }); current = null; }
				out.push({ kind: "footer", ev: e, key: k });
				continue;
			}
			if (e.kind === "model_response") {
				if (current) out.push({ kind: "turn", ...current });
				current = { parent: e, parentKey: k, children: [] };
				continue;
			}
			if (e.kind === "tool_call") {
				if (!current) current = { parent: e, parentKey: k, children: [] };
				else current.children.push({ ev: e, key: k });
				continue;
			}
			if (current) current.children.push({ ev: e, key: k });
		}
		if (current) out.push({ kind: "turn", ...current });
		return out;
	});

	const activeKey = $derived.by(() => {
		const t = ui.currentT;
		if (t === null) return null;
		let best: string | null = null;
		for (const e of events) {
			if (e.ts_ns <= t) best = eventKey(e);
			else break;
		}
		return best;
	});

	let bodyEl: HTMLDivElement | null = $state(null);

	// Keep the active row visible during playback / next / prev / scrub.
	// Use `nearest` so we scroll only when the row falls outside the
	// viewport — matches Blender / AE timeline panel behavior of "follow
	// playhead, don't yank the user when they're already looking at it".
	$effect(() => {
		const k = activeKey;
		if (!k || !bodyEl) return;
		const row = bodyEl.querySelector(`[data-event-key="${CSS.escape(k)}"]`) as HTMLElement | null;
		if (!row) return;
		const rb = row.getBoundingClientRect();
		const cb = bodyEl.getBoundingClientRect();
		if (rb.top < cb.top || rb.bottom > cb.bottom) {
			row.scrollIntoView({ block: "nearest", behavior: "smooth" });
		}
	});

	function severityColor(sev: string): string {
		if (sev === "error") return "var(--status-error)";
		if (sev === "warn") return "var(--status-warn)";
		if (sev === "pending") return "var(--status-live)";
		return "var(--status-ok)";
	}

	function focus(key: string) {
		ui.focused = { kind: "event", id: key };
	}

	const rowBase =
		"grid w-full items-center text-left cursor-pointer transition-colors hover:bg-[var(--surface-3)]";
	const rowGrid = "grid-cols-[2px_16px_8px_minmax(7rem,11rem)_minmax(0,1fr)] gap-[6px] pr-2";
</script>

<div
	class="flex flex-col h-full min-h-0 border border-[var(--border-soft)] bg-[var(--surface-1)] text-[12.5px] text-[var(--text-primary)]"
	style:font-variant-numeric="tabular-nums slashed-zero"
	data-testid="trace-tree"
>
	<div class="h-6 flex items-center gap-2 px-2 bg-[var(--surface-2)] border-b border-[var(--border-soft)] text-[11px] text-[var(--text-secondary)]">
		<span>trace</span>
		<span class="text-[var(--text-muted)]">{events.length} events</span>
	</div>
	<div bind:this={bodyEl} class="flex-1 min-h-0 overflow-auto">
		{#each groups as g (g.kind === "turn" ? g.parentKey : g.key)}
			{#if g.kind === "header" || g.kind === "footer"}
				{@const sev = eventSeverity(g.ev)}
				{@const isActive = activeKey === g.key}
				{@const selected = ui.focused?.kind === "event" && ui.focused.id === g.key}
				<button
					type="button"
					class="{rowBase} {rowGrid} h-6 {selected ? 'bg-[var(--surface-3)]' : ''}"
					onclick={() => focus(g.key)}
					data-testid="trace-row"
					data-row-kind={g.ev.kind}
					data-event-key={g.key}
				>
					<span class="block self-stretch w-[2px]" style:background={isActive ? "var(--accent)" : "transparent"}></span>
					<span class="inline-block w-3 h-3"></span>
					<span class="inline-block w-[6px] h-[6px]" style:background={severityColor(sev)}></span>
					<span class="font-mono text-[11.5px] truncate">{eventLabel(g.ev)}</span>
					<span class="text-[var(--text-secondary)] text-[11.5px] truncate">{eventSummary(g.ev)}</span>
				</button>
			{:else if g.kind === "turn"}
				{@const expanded = !ui.expandedTrace.has(g.parentKey)}
				{@const sev = eventSeverity(g.parent)}
				{@const parentActive = activeKey === g.parentKey}
				{@const parentSelected = ui.focused?.kind === "event" && ui.focused.id === g.parentKey}
				<div
					role="button"
					tabindex="0"
					class="{rowBase} {rowGrid} h-6 {parentSelected ? 'bg-[var(--surface-3)]' : ''}"
					onclick={(e) => {
						const tgt = e.target as HTMLElement;
						if (tgt.closest('[data-testid="trace-caret"]')) return;
						focus(g.parentKey);
					}}
					onkeydown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); focus(g.parentKey); } }}
					data-testid="trace-row"
					data-row-kind={g.parent.kind}
					data-event-key={g.parentKey}
				>
					<span class="block self-stretch w-[2px]" style:background={parentActive ? "var(--accent)" : "transparent"}></span>
					<span
						role="button"
						tabindex="-1"
						class="inline-flex items-center justify-center w-4 h-4 text-[var(--text-muted)] cursor-pointer"
						aria-expanded={expanded}
						onclick={(e) => { e.stopPropagation(); ui.toggleTrace(g.parentKey); }}
						data-testid="trace-caret"
					>
						{#if expanded}<ChevronDown size="12" />{:else}<ChevronRight size="12" />{/if}
					</span>
					<span class="inline-block w-[6px] h-[6px]" style:background={severityColor(sev)}></span>
					<span class="font-mono text-[11.5px] truncate">{eventLabel(g.parent)}</span>
					<span class="text-[var(--text-secondary)] text-[11.5px] truncate">{eventSummary(g.parent)}</span>
				</div>
				{#each g.children as child (child.key)}
					{@const csev = eventSeverity(child.ev)}
					{@const cActive = activeKey === child.key}
					{@const cSelected = ui.focused?.kind === "event" && ui.focused.id === child.key}
					{#if expanded}
						<button
							type="button"
							class="{rowBase} {rowGrid} h-6 pl-[18px] {cSelected ? 'bg-[var(--surface-3)]' : ''}"
							onclick={() => focus(child.key)}
							data-testid="trace-row"
							data-row-kind={child.ev.kind}
							data-event-key={child.key}
						>
							<span class="block self-stretch w-[2px]" style:background={cActive ? "var(--accent)" : "transparent"}></span>
							<span class="inline-block w-3 h-3"></span>
							<span class="inline-block w-[6px] h-[6px]" style:background={severityColor(csev)}></span>
							<span class="font-mono text-[11.5px] truncate">{eventLabel(child.ev)}</span>
							<span class="text-[var(--text-secondary)] text-[11.5px] truncate">{eventSummary(child.ev)}</span>
						</button>
					{/if}
				{/each}
			{/if}
		{/each}
	</div>
</div>
