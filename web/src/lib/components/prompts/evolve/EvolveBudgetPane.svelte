<script lang="ts">
	// Detail pane for the Budget slot. Three numeric fields the user
	// has to confirm before launching: max iterations, cost cap, score
	// target. Cost cap is the only required one (no default — accidentally
	// launching at $0 is a real-money trap; same rule the original
	// dialog enforced).
	import EvolveSlotDetail from "./EvolveSlotDetail.svelte";
	import { Input } from "$lib/components/ui/input";

	interface Props {
		iterationBudget: number;
		costBudget: string;
		scoreTarget: string;
		disabled: boolean;
		onIterationBudgetChange: (n: number) => void;
		onCostBudgetChange: (s: string) => void;
		onScoreTargetChange: (s: string) => void;
	}
	let {
		iterationBudget,
		costBudget,
		scoreTarget,
		disabled,
		onIterationBudgetChange,
		onCostBudgetChange,
		onScoreTargetChange,
	}: Props = $props();
</script>

<EvolveSlotDetail
	crumbs={["Budget · when the loop should stop"]}
	testid="evolve-budget-pane"
>
	<div class="grid">
		<label class="field">
			<span class="field-label">Iterations</span>
			<Input
				type="number"
				min="1"
				max="100"
				value={iterationBudget}
				oninput={(e) => onIterationBudgetChange(Number((e.currentTarget as HTMLInputElement).value))}
				disabled={disabled}
				data-testid="evolve-iter-budget"
			/>
			<span class="field-hint">max rewrite cycles</span>
		</label>
		<label class="field">
			<span class="field-label">Cost cap (USD) <span class="req">*</span></span>
			<Input
				type="number"
				step="0.001"
				min="0.001"
				placeholder="0.50"
				value={costBudget}
				oninput={(e) => onCostBudgetChange((e.currentTarget as HTMLInputElement).value)}
				disabled={disabled}
				data-testid="evolve-cost-budget"
			/>
			<span class="field-hint">stops when cumulative spend hits this</span>
		</label>
		<label class="field">
			<span class="field-label">Score target</span>
			<Input
				type="number"
				step="0.01"
				min="0"
				max="1"
				placeholder="—"
				value={scoreTarget}
				oninput={(e) => onScoreTargetChange((e.currentTarget as HTMLInputElement).value)}
				disabled={disabled}
				data-testid="evolve-score-target"
			/>
			<span class="field-hint">stop early if reached (0–1)</span>
		</label>
	</div>
	<p class="footnote">
		Loop ends when cost cap or iteration budget is hit, whichever comes first.
		STOP-ALL in the top bar is reachable at any time.
	</p>
</EvolveSlotDetail>

<style>
	.grid {
		display: grid;
		grid-template-columns: 1fr 1fr 1fr;
		gap: 12px;
	}
	.field { display: grid; gap: 4px; min-width: 0; }
	.field-label {
		font-size: 11px;
		color: var(--text-secondary);
		font-family: var(--font-mono);
	}
	.field-hint {
		font-size: 10px;
		color: var(--text-muted);
		line-height: 1.3;
	}
	.req { color: var(--status-error); margin-left: 1px; }
	.footnote {
		margin: 16px 0 0;
		padding: 6px 8px;
		font-size: 10.5px;
		color: var(--text-muted);
		line-height: 1.4;
		border-left: 2px solid var(--border-soft);
	}
</style>
