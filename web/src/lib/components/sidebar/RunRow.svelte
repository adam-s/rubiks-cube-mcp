<script lang="ts">
	import type { RecentRun } from "$lib/api";
	import { timeago } from "$lib/format";
	import { Check, X, Loader2, AlertTriangle } from "lucide-svelte";
	import { ui } from "$lib/stores/ui.svelte";

	interface Props {
		run: RecentRun;
		active: boolean;
		live?: boolean;
	}
	let { run, active, live = false }: Props = $props();

	const Icon = $derived.by(() => {
		if (live) return Loader2;
		if (run.status === "solved") return Check;
		if (run.status === "error" || run.status === "abandoned") return AlertTriangle;
		return X;
	});
	const iconColor = $derived.by(() => {
		if (live) return "var(--status-live)";
		if (run.status === "solved") return "var(--status-ok)";
		if (run.status === "error") return "var(--status-error)";
		if (run.status === "abandoned") return "var(--status-warn)";
		if (run.status === "cancelled") return "var(--status-cancel)";
		return "var(--text-muted)";
	});

	const meta = $derived((run as unknown as { meta?: Record<string, unknown> }).meta ?? {});
	const provider = $derived(typeof meta.provider === "string" ? meta.provider : null);
	const model = $derived(typeof meta.model === "string" ? meta.model : null);
	const agentName = $derived(typeof meta.agent_name === "string" ? meta.agent_name : null);
	const costRaw = $derived(typeof meta.cost_usd === "number" ? (meta.cost_usd as number) : null);
	const turnsRaw = $derived(typeof meta.n_turns === "number" ? (meta.n_turns as number) : null);
	// Loop attribution. Two flavors: orchestrator runs (kind ===
	// "orchestrator" — short LLM call writing the next prompt body)
	// and solver runs (the cube-solving sub-run launched by the loop).
	// Rendering both with a `loop` pill — orchestrator runs get an
	// extra subtle "orch" affix so they read distinctly in the list.
	const loopId = $derived(typeof meta.loop_id === "string" ? meta.loop_id : null);
	const loopKind = $derived(meta.kind === "orchestrator" ? "orch" : null);

	const label = $derived.by(() => {
		if (model) return model;
		if (agentName) return agentName;
		if (provider) return provider;
		return run.run_id.slice(-8);
	});
	const verdict = $derived((live ? "live" : run.status).replace(/_/g, " "));
	const metric = $derived.by(() => {
		if (costRaw && costRaw > 0) return `$${costRaw.toFixed(4)}`;
		if (turnsRaw !== null) return `${turnsRaw} turns`;
		return null;
	});

	function onClick() {
		ui.focused = {
			kind: "run",
			id: run.run_id,
			session_id: run.session_id,
			workspace: run.workspace,
		};
	}
</script>

<button
	type="button"
	onclick={onClick}
	class="dash-runrow"
	class:active
	data-testid="run-row"
	data-run-id={run.run_id}
>
	<span class="rail" aria-hidden="true"></span>
	<span class="icon"><Icon style="color: {iconColor}; width: 12px; height: 12px;" /></span>
	<span class="lbl">{label}</span>
	{#if loopId}
		<span
			class="loop-pill"
			data-orch={loopKind === "orch"}
			title={loopKind === "orch"
				? "Orchestrator run — generated this iteration's prompt"
				: "Solver run — launched by an evolution loop"}
		>{loopKind === "orch" ? "orch" : "loop"}</span>
	{/if}
	<span class="verdict" data-verdict={verdict}>{verdict}</span>
	<span class="metric">{metric ?? ""}</span>
	<span class="age">{run.started_ns ? timeago(run.started_ns) : ""}</span>
</button>

<style>
	.loop-pill {
		grid-column: pill;
		display: inline-flex;
		align-items: center;
		padding: 0 5px;
		height: 13px;
		border-radius: 2px;
		font-family: "JetBrains Mono", ui-monospace, monospace;
		font-size: 9px;
		color: var(--text-muted);
		border: 1px solid var(--border-soft);
		text-transform: lowercase;
		letter-spacing: 0.04em;
		align-self: center;
	}
	.loop-pill[data-orch="true"] {
		color: var(--accent, var(--text-secondary));
		border-color: var(--accent, var(--border));
	}
</style>
