<script lang="ts">
	import type { WizardStep } from "$lib/stores/ui.svelte";

	interface StepDef {
		key: WizardStep;
		label: string;
		// Optional concrete value the step has captured (e.g. the picked
		// prompt's name, the picked agent's name). Rendered alongside the
		// label when the step is `done` or `locked`, so the user sees
		// "Prompt · solve-cube-basic" instead of just "Prompt · locked".
		value?: string | null;
	}
	interface Props {
		steps: StepDef[];
		current: WizardStep;
		// Map of step key → state. Defaults to "pending" before current,
		// "active" at current, "pending" after.
		stateOf?: (s: WizardStep) => "locked" | "active" | "done" | "pending";
		onClick?: (s: WizardStep) => void;
	}
	let { steps, current, stateOf, onClick }: Props = $props();

	function defaultState(s: WizardStep): "locked" | "active" | "done" | "pending" {
		const idxCurrent = steps.findIndex((x) => x.key === current);
		const idxThis = steps.findIndex((x) => x.key === s);
		if (idxThis === idxCurrent) return "active";
		if (idxThis < idxCurrent) return "done";
		return "pending";
	}
</script>

<div class="stepper" role="tablist" aria-label="Wizard steps">
	{#each steps as s, i (s.key)}
		{@const state = stateOf ? stateOf(s.key) : defaultState(s.key)}
		<button
			type="button"
			role="tab"
			class="step state-{state}"
			class:locked={state === "locked"}
			aria-selected={s.key === current}
			tabindex={s.key === current ? 0 : -1}
			disabled={state === "pending"}
			onclick={() => onClick?.(s.key)}
			data-testid="wizard-step"
			data-step={s.key}
			data-state={state}
		>
			<span class="num">{i + 1}</span>
			<span class="label">{s.label}</span>
			{#if (state === "done" || state === "locked") && s.value}
				<span class="val" data-testid="wizard-step-value">{s.value}</span>
			{/if}
		</button>
		{#if i < steps.length - 1}
			<span class="sep" aria-hidden="true"></span>
		{/if}
	{/each}
</div>

<style>
	.stepper {
		display: flex;
		align-items: center;
		gap: 6px;
		padding: 4px 0 12px 0;
	}
	.step {
		display: flex;
		align-items: center;
		gap: 6px;
		background: transparent;
		border: 0;
		padding: 4px 6px;
		border-radius: 4px;
		cursor: pointer;
		font-family: var(--font-mono);
		font-size: 11px;
		color: var(--text-muted);
	}
	.step:disabled { cursor: not-allowed; opacity: 0.6; }
	.step .num {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		width: 18px;
		height: 18px;
		border-radius: 50%;
		background: var(--surface-3);
		color: var(--text-secondary);
		font-size: 10px;
		font-weight: 600;
	}
	.step.state-active .num {
		background: var(--accent);
		color: white;
	}
	.step.state-active .label { color: var(--text-primary); font-weight: 600; }
	.step.state-done .num {
		background: var(--surface-3);
		color: var(--accent);
		border: 1px solid var(--accent);
	}
	.step.state-done .label { color: var(--text-secondary); }
	.step.state-locked .num {
		background: var(--surface-3);
		color: var(--text-muted);
	}
	.step .val {
		color: var(--text-secondary);
		font-size: 10.5px;
		max-width: 140px;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.step.state-locked .val { color: var(--text-muted); }
	.step.state-done .val { color: var(--accent); }
	.sep {
		flex: 0 0 16px;
		height: 1px;
		background: var(--border-soft);
	}
</style>
