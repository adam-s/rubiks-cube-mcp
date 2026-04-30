<script lang="ts">
	// Left rail of EvolveDialog's master-detail body. Four fixed slots —
	// Coach, Solver, Prompt, Budget. Each row shows label + summary, and
	// the active row gets the 2px accent rail at row-start (same idiom
	// as PromptList / VersionList).
	//
	// Required-but-empty slots get a [required] pill so the rail also
	// reads as a launch-readiness checklist.

	export type SlotId = "coach" | "solver" | "prompt" | "budget";

	export interface Slot {
		id: SlotId;
		label: string;
		summary: string;
		required?: boolean;  // shows [required] pill when summary === "—" or "(missing)"
		missing?: boolean;   // true when summary signals an unfilled required field
	}

	interface Props {
		slots: Slot[];
		activeId: SlotId;
		onSelect: (id: SlotId) => void;
	}
	let { slots, activeId, onSelect }: Props = $props();
</script>

<nav class="rail" aria-label="Evolve dialog sections" data-testid="evolve-slot-rail">
	<ul>
		{#each slots as s (s.id)}
			<li>
				<button
					type="button"
					class="row"
					class:active={activeId === s.id}
					onclick={() => onSelect(s.id)}
					aria-pressed={activeId === s.id}
					data-testid={`evolve-slot-${s.id}`}
				>
					<span class="row-rail" aria-hidden="true"></span>
					<span class="row-body">
						<span class="row-label">
							{s.label}
							{#if s.required && s.missing}
								<span class="pill-required" title="Required to start the loop">required</span>
							{/if}
						</span>
						<span class="row-summary" class:missing={s.missing}>{s.summary}</span>
					</span>
				</button>
			</li>
		{/each}
	</ul>
</nav>

<style>
	.rail {
		flex: 0 0 auto;
		width: 200px;
		border-right: 1px solid var(--border-soft);
		background: var(--surface-1);
		overflow-y: auto;
	}
	ul {
		list-style: none;
		margin: 0;
		padding: 4px 0;
		display: grid;
		gap: 1px;
	}
	.row {
		display: grid;
		grid-template-columns: 2px 1fr;
		width: 100%;
		padding: 0;
		background: transparent;
		border: 0;
		text-align: left;
		cursor: pointer;
		transition: background 80ms ease-out;
		font-family: inherit;
	}
	.row:hover { background: var(--surface-2); }
	.row.active { background: var(--accent-soft); }
	.row:focus-visible { outline: 1px solid var(--accent); outline-offset: -1px; }

	.row-rail {
		grid-column: 1;
		align-self: stretch;
		background: transparent;
	}
	.row.active .row-rail { background: var(--accent); }

	.row-body {
		grid-column: 2;
		display: grid;
		gap: 2px;
		padding: 8px 10px;
		min-width: 0;
	}
	.row-label {
		display: flex;
		align-items: baseline;
		gap: 6px;
		font-family: var(--font-mono);
		font-size: 11px;
		color: var(--text-primary);
	}
	.row-summary {
		font-family: var(--font-mono);
		font-size: 10px;
		color: var(--text-muted);
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.row-summary.missing {
		color: var(--text-disabled);
	}
	.pill-required {
		display: inline-flex;
		align-items: center;
		padding: 0 5px;
		height: 13px;
		font-size: 9px;
		text-transform: lowercase;
		letter-spacing: 0.04em;
		color: var(--status-error);
		background: transparent;
		border: 1px solid var(--status-error);
		border-radius: 2px;
		opacity: var(--opacity-soft);
	}
</style>
