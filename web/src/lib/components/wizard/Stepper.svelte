<script lang="ts">
	import type { WizardStep } from "$lib/stores/ui.svelte";
	import { Check } from "lucide-svelte";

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
			aria-selected={s.key === current}
			aria-current={s.key === current ? "step" : undefined}
			tabindex={s.key === current ? 0 : -1}
			disabled={state === "pending"}
			onclick={() => onClick?.(s.key)}
			data-testid="wizard-step"
			data-step={s.key}
			data-state={state}
		>
			<span class="step-main">
				<span class="num" aria-hidden="true">
					{#if state === "done" || state === "locked"}
						<Check size="12" strokeWidth={2.6} />
					{:else}
						{i + 1}
					{/if}
				</span>
				<span class="label">{s.label}</span>
			</span>
			{#if (state === "done" || state === "locked") && s.value}
				<span class="val" data-testid="wizard-step-value">{s.value}</span>
			{/if}
		</button>
	{/each}
</div>

<style>
	.stepper {
		display: grid;
		grid-template-columns: repeat(3, minmax(0, 1fr));
		gap: 6px;
		padding: 2px 0 12px 0;
	}
	.step {
		position: relative;
		display: grid;
		gap: 6px;
		min-width: 0;
		background: var(--surface-1);
		border: 1px solid var(--border-soft);
		border-bottom-color: var(--border);
		padding: 7px 9px 8px;
		border-radius: 4px;
		cursor: pointer;
		font-family: var(--font-mono);
		font-size: 11px;
		color: var(--text-secondary);
		text-align: left;
		transition:
			background var(--motion-snap) var(--ease-out),
			border-color var(--motion-snap) var(--ease-out),
			color var(--motion-snap) var(--ease-out);
	}
	.step::after {
		content: "";
		position: absolute;
		left: 8px;
		right: 8px;
		bottom: -1px;
		height: 2px;
		background: transparent;
	}
	.step:not(:disabled):hover {
		background: var(--surface-2);
		border-color: var(--border);
	}
	.step:disabled { cursor: not-allowed; color: var(--text-muted); }
	.step-main {
		display: flex;
		align-items: center;
		gap: 7px;
		min-width: 0;
	}
	.step .num {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		flex: 0 0 auto;
		width: 16px;
		height: 16px;
		border-radius: 999px;
		background: var(--surface-3);
		color: var(--text-secondary);
		font-size: 10px;
		font-weight: 600;
	}
	.step .label {
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.step.state-active {
		background: var(--surface-2);
		border-color: color-mix(in srgb, var(--accent) 54%, var(--border));
		color: var(--text-primary);
	}
	.step.state-active::after { background: var(--accent); }
	.step.state-active .num {
		background: var(--accent);
		color: white;
	}
	.step.state-active .label { color: var(--text-primary); font-weight: 600; }
	.step.state-done,
	.step.state-locked {
		background: color-mix(in srgb, var(--surface-2) 72%, var(--surface-1));
	}
	.step.state-done .num {
		background: color-mix(in srgb, var(--accent) 16%, var(--surface-3));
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
		max-width: 100%;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
		padding-left: 23px;
	}
	.step.state-locked .val { color: var(--text-muted); }
	.step.state-done .val { color: var(--accent); }

	@media (max-width: 520px) {
		.stepper { gap: 4px; }
		.step { padding: 7px 7px 8px; }
		.step-main { gap: 5px; }
		.step .num { width: 15px; height: 15px; font-size: 9px; }
		.step .label { font-size: 10.5px; }
		.step .val { display: none; }
	}
</style>
