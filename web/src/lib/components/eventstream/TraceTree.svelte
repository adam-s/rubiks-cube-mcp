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

	// Clicking a trace row is "show me this moment" — focus AND time both
	// move together so the cube, playhead, and inspector all land on the
	// event the user pointed at. Splitting these (focus only, time stays
	// put) was the long-standing bug behind "click run_start, nothing
	// scrolls into place."
	function focus(ev: RunEvent, key: string) {
		ui.focused = { kind: "event", id: key };
		if (typeof ev.ts_ns === "number") ui.currentT = ev.ts_ns;
	}
</script>

<div class="trace" data-testid="trace-tree">
	<div class="head">
		<span>trace</span>
		<span class="count">{events.length} events</span>
		<span class="head-cols" aria-hidden="true">
			<span>kind</span>
			<span>detail</span>
		</span>
	</div>
	<div bind:this={bodyEl} class="body">
		{#each groups as g (g.kind === "turn" ? g.parentKey : g.key)}
			{#if g.kind === "header" || g.kind === "footer"}
				{@const sev = eventSeverity(g.ev)}
				{@const isActive = activeKey === g.key}
				{@const selected = ui.focused?.kind === "event" && ui.focused.id === g.key}
				<button
					type="button"
					class="row"
					class:selected
					onclick={() => focus(g.ev, g.key)}
					data-testid="trace-row"
					data-row-kind={g.ev.kind}
					data-event-key={g.key}
				>
					<span class="rail" style:background={isActive ? "var(--accent)" : "transparent"}></span>
					<span class="caret-spacer"></span>
					<span class="sev" style:background={severityColor(sev)}></span>
					<span class="lbl">{eventLabel(g.ev)}</span>
					<span class="summary">{eventSummary(g.ev)}</span>
				</button>
			{:else if g.kind === "turn"}
				{@const expanded = !ui.expandedTrace.has(g.parentKey)}
				{@const sev = eventSeverity(g.parent)}
				{@const parentActive = activeKey === g.parentKey}
				{@const parentSelected = ui.focused?.kind === "event" && ui.focused.id === g.parentKey}
				<div
					role="button"
					tabindex="0"
					class="row"
					class:selected={parentSelected}
					onclick={(e) => {
						const tgt = e.target as HTMLElement;
						if (tgt.closest('[data-testid="trace-caret"]')) return;
						focus(g.parent, g.parentKey);
					}}
					onkeydown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); focus(g.parent, g.parentKey); } }}
					data-testid="trace-row"
					data-row-kind={g.parent.kind}
					data-event-key={g.parentKey}
				>
					<span class="rail" style:background={parentActive ? "var(--accent)" : "transparent"}></span>
					<button
						type="button"
						class="caret"
						aria-expanded={expanded}
						onclick={(e) => { e.stopPropagation(); ui.toggleTrace(g.parentKey); }}
						data-testid="trace-caret"
					>
						{#if expanded}<ChevronDown size="12" />{:else}<ChevronRight size="12" />{/if}
					</button>
					<span class="sev" style:background={severityColor(sev)}></span>
					<span class="lbl">{eventLabel(g.parent)}</span>
					<span class="summary">{eventSummary(g.parent)}</span>
				</div>
				{#each g.children as child (child.key)}
					{@const csev = eventSeverity(child.ev)}
					{@const cActive = activeKey === child.key}
					{@const cSelected = ui.focused?.kind === "event" && ui.focused.id === child.key}
					{#if expanded}
						<button
							type="button"
							class="row child"
							class:selected={cSelected}
							onclick={() => focus(child.ev, child.key)}
							data-testid="trace-row"
							data-row-kind={child.ev.kind}
							data-event-key={child.key}
						>
							<span class="rail" style:background={cActive ? "var(--accent)" : "transparent"}></span>
							<span class="caret-spacer"></span>
							<span class="sev" style:background={severityColor(csev)}></span>
							<span class="lbl">{eventLabel(child.ev)}</span>
							<span class="summary">{eventSummary(child.ev)}</span>
						</button>
					{/if}
				{/each}
			{/if}
		{/each}
	</div>
</div>

<style>
	.trace {
		display: flex;
		flex-direction: column;
		height: 100%;
		min-height: 0;
		background: var(--surface-1);
		border: 1px solid var(--border-soft);
		color: var(--text-primary);
		font-family: var(--font-sans);
		font-size: 12px;
		font-variant-numeric: tabular-nums slashed-zero;
	}
	.head {
		height: var(--row-default);
		display: grid;
		grid-template-columns: auto auto 1fr;
		align-items: center;
		gap: 8px;
		padding: 0 8px;
		background: var(--surface-2);
		border-bottom: 1px solid var(--border-soft);
		font-family: var(--font-mono);
		font-size: 11px;
		color: var(--text-secondary);
	}
	.head .count { color: var(--text-muted); }
	.head-cols {
		display: grid;
		grid-template-columns: minmax(7rem, 11rem) minmax(0, 1fr);
		gap: 6px;
		justify-self: stretch;
		color: var(--text-muted);
	}
	.body { flex: 1; min-height: 0; overflow: auto; }
	.row {
		display: grid;
		grid-template-columns: 2px 16px 8px minmax(7rem, 11rem) minmax(0, 1fr);
		gap: 6px;
		width: 100%;
		height: var(--row-default);
		padding: 0 8px 0 0;
		align-items: center;
		text-align: left;
		cursor: pointer;
		background: transparent;
		border: 0;
		color: inherit;
		font: inherit;
		transition: background var(--motion-snap) var(--ease-out);
	}
	.row:hover { background: var(--surface-3); }
	.row.selected { background: var(--surface-3); }
	.row:focus-visible { outline: 1px solid var(--accent); outline-offset: -1px; }
	.row.child { padding-left: 18px; }
	.rail { display: block; align-self: stretch; width: 2px; }
	.caret {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		width: 16px;
		height: 16px;
		color: var(--text-muted);
		cursor: pointer;
		background: transparent;
		border: 0;
		padding: 0;
	}
	.caret:hover { color: var(--text-secondary); }
	.caret-spacer { display: inline-block; width: 12px; height: 12px; }
	.sev { display: inline-block; width: 6px; height: 6px; }
	.lbl {
		font-family: var(--font-mono);
		font-size: 11px;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.summary {
		color: var(--text-secondary);
		font-size: 11px;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
</style>
