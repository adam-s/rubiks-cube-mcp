<script lang="ts">
	// Coach-prompts list. The divergent stats column for the coach kind
	// is "linked from N orchestrator agents" — that's what tells the
	// user whether a coach is actually in use, and surfaces the
	// 1-to-many cardinality (one coach prompt can drive multiple
	// orchestrator agents simultaneously).
	import type { CoachPromptListItem } from "$lib/api";
	import { ui } from "$lib/stores/ui.svelte";
	import { timeago } from "$lib/format";
	import { Pill } from "$lib/components/ui/pill";

	interface Props {
		prompts: CoachPromptListItem[];
		activeId: string | null;
	}
	let { prompts, activeId }: Props = $props();

	function pick(id: string) {
		ui.activePromptId = id;
		ui.focused = { kind: "prompt", id };
	}
</script>

<div class="pl" data-testid="coach-prompts-list">
	{#if prompts.length === 0}
		<p class="empty" data-testid="coach-prompts-empty">
			No coach prompts yet. Coaches are the system prompts that
			orchestrator agents use to rewrite a target prompt. Click
			<span class="empty-hl">"+ new coach"</span> to start from the
			default coaching template.
		</p>
	{:else}
		<ul class="grid">
			{#each prompts as p (p.id)}
				{@const active = activeId === p.id}
				<li
					class="row"
					class:active
					data-testid="prompt-list-row"
					data-prompt-id={p.id}
					data-active={active ? "true" : "false"}
				>
					<button
						type="button"
						class="row-body"
						onclick={() => pick(p.id)}
						aria-pressed={active}
					>
						<span class="rail" aria-hidden="true"></span>
						<span class="line-1">
							<span class="identity" data-testid="prompt-list-name-{p.id}">{p.name}</span>
							<Pill label={`v${p.version}`} />
						</span>
						<span class="cell linked">
							{p.linked_agent_count}
							{p.linked_agent_count === 1 ? "agent" : "agents"}
						</span>
						<span class="time">{timeago(p.created_ns)}</span>
					</button>
				</li>
			{/each}
		</ul>
	{/if}
</div>

<style>
	.pl {
		flex: 1 1 auto;
		display: flex;
		flex-direction: column;
		min-height: 0;
		overflow: hidden;
	}
	.empty {
		padding: 12px;
		color: var(--text-muted);
		font-size: 11px;
		line-height: 1.5;
	}
	.empty-hl {
		color: var(--accent);
		font-family: var(--font-mono);
		font-size: 10.5px;
	}
	/* Coach rows have a different stats shape than target rows — one
	   cell ("linked from N agents") instead of three (runs / pct /
	   cost). Two-column grid is enough; subgrid still lets the time
	   column align across rows. */
	.grid {
		flex: 1 1 auto;
		overflow-y: auto;
		list-style: none;
		margin: 0;
		padding: 4px 0;
		display: grid;
		grid-template-columns:
			[rail] 2px
			[body] minmax(0, 1fr)
			[linked] auto
			[stretch] minmax(0, 1fr)
			[time] auto;
		grid-auto-rows: max-content;
		align-content: start;
		row-gap: 1px;
	}
	.row {
		display: grid;
		grid-template-columns: subgrid;
		grid-column: 1 / -1;
		align-items: stretch;
		transition: background 80ms ease-out;
	}
	.row:hover { background: var(--surface-2); }
	.row.active { background: var(--accent-soft); }
	.row-body {
		display: grid;
		grid-template-columns: subgrid;
		grid-column: 1 / -1;
		grid-template-rows: auto auto;
		row-gap: 3px;
		column-gap: 12px;
		align-items: center;
		padding: 6px 10px 6px 0;
		background: transparent;
		border: 0;
		text-align: left;
		cursor: pointer;
		color: var(--text-primary);
		font-family: var(--font-sans);
		font-size: 11.5px;
		font-variant-numeric: tabular-nums slashed-zero;
	}
	.row-body:focus-visible { outline: 1px solid var(--accent); outline-offset: -1px; }
	.rail {
		grid-column: rail;
		grid-row: 1 / span 2;
		width: 2px;
		align-self: stretch;
		background: transparent;
	}
	.row.active .rail { background: var(--accent); }
	.line-1 {
		grid-column: body / -1;
		grid-row: 1;
		display: flex;
		align-items: center;
		gap: 8px;
		min-width: 0;
	}
	.identity {
		font-weight: 500;
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.cell {
		grid-row: 2;
		font-family: var(--font-mono);
		font-size: 10.5px;
		color: var(--text-muted);
	}
	.cell.linked {
		grid-column: body;
		text-align: left;
		color: var(--text-secondary);
	}
	.time {
		grid-column: time;
		grid-row: 2;
		justify-self: end;
		color: var(--text-muted);
		font-family: var(--font-mono);
		font-size: 10px;
		letter-spacing: 0.02em;
		white-space: nowrap;
	}
</style>
