<script lang="ts">
	// Pipeline-as-data strip at the top of EvolveDialog. Borrows from
	// Logic Pro's plug-in chain: three pill nodes connected by arrows,
	// loop indicator on the right. Read it left-to-right and you know
	// what's about to run.
	import type { Agent, Prompt } from "$lib/api";

	interface Props {
		prompt: Prompt | null;
		coach: Agent | null;
		solver: Agent | null;
	}
	let { prompt, coach, solver }: Props = $props();

	const promptLabel = $derived(prompt ? `${prompt.name}` : "no prompt");
	const coachLabel = $derived(coach ? `${coach.name}` : "no coach");
	const solverLabel = $derived(solver ? `${solver.name}` : "no solver");
</script>

<div class="strip" data-testid="evolve-pipeline-strip">
	<span class="rail" aria-hidden="true"></span>
	<div class="node node-prompt" title="The prompt to evolve">
		<span class="node-tag">prompt</span>
		<span class="node-name">{promptLabel}</span>
	</div>
	<span class="arrow" aria-hidden="true">→</span>
	<div class="node node-coach" title="The orchestrator agent that rewrites">
		<span class="node-tag">coach</span>
		<span class="node-name">{coachLabel}</span>
	</div>
	<span class="arrow" aria-hidden="true">→</span>
	<div class="node node-solver" title="The solver agent that runs and scores">
		<span class="node-tag">solver</span>
		<span class="node-name">{solverLabel}</span>
	</div>
	<span class="loop" aria-hidden="true">
		<span class="loop-glyph">⟲</span>
		<span class="loop-text">until budget / score</span>
	</span>
</div>

<style>
	.strip {
		position: relative;
		display: flex;
		align-items: center;
		gap: 8px;
		padding: 10px 12px 10px 12px;
		background: var(--surface-1);
		border: 1px solid var(--border-soft);
		border-radius: 4px;
		font-family: var(--font-mono);
		font-size: 10.5px;
		overflow: hidden;
	}
	.rail {
		position: absolute;
		top: 0;
		left: 0;
		right: 0;
		height: 1px;
		background: var(--accent);
		opacity: var(--opacity-strong);
		pointer-events: none;
	}
	.node {
		display: flex;
		align-items: baseline;
		gap: 6px;
		min-width: 0;
		flex: 0 1 auto;
		padding: 3px 8px;
		background: var(--surface-2);
		border: 1px solid var(--border-element);
		border-radius: 3px;
	}
	.node-tag {
		color: var(--text-muted);
		font-size: 9.5px;
		text-transform: lowercase;
		letter-spacing: 0.04em;
	}
	.node-name {
		color: var(--text-primary);
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.arrow {
		flex-shrink: 0;
		color: var(--text-muted);
	}
	.loop {
		display: inline-flex;
		align-items: baseline;
		gap: 6px;
		margin-left: auto;
		flex-shrink: 0;
		color: var(--text-muted);
	}
	.loop-glyph {
		font-size: 14px;
		color: var(--accent);
		opacity: var(--opacity-strong);
	}
	.loop-text {
		font-size: 9.5px;
		text-transform: lowercase;
		letter-spacing: 0.04em;
	}
</style>
