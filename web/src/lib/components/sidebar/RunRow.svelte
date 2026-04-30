<script lang="ts">
	import type { RecentRun } from "$lib/api";
	import { timeago } from "$lib/format";
	import { Check, X, Loader2, AlertTriangle, ChevronRight, ChevronDown } from "lucide-svelte";
	import { ui } from "$lib/stores/ui.svelte";

	interface TokensOverride { in: number; out: number }

	interface Props {
		run: RecentRun;
		active: boolean;
		live?: boolean;
		// Indentation depth — 0 = top-level row, 1 = solver nested under
		// an orchestrator. The CSS reads `data-depth` and shifts the
		// icon column over by 14px without breaking subgrid alignment.
		depth?: number;
		// Override the per-cell numbers shown in this row. Used by the
		// `RunListItem` loop wrapper to render the orchestrator row with
		// the loop's *rollup* totals (orchestrator + every solver) rather
		// than just the orchestrator's own numbers. `null` falls back to
		// reading the run's own meta. `undefined` is the no-override
		// default — the row renders its own meta.
		tokensOverride?: TokensOverride | null;
		costOverride?: number | null;
		turnsOverride?: number | null;
		// Expansion affordance. When `onToggle` is set, the icon column
		// becomes a button: clicking it fires `onToggle` (collapse /
		// expand the loop). The status icon stays alongside the chevron
		// so a glance still reads the run's verdict. `expanded` controls
		// the chevron direction.
		expanded?: boolean;
		onToggle?: () => void;
		// Marks this row as the rollup parent of a loop. Drives the
		// `data-rollup="true"` styling so the orchestrator row reads
		// like a slightly bolder header above its solvers.
		rollup?: boolean;
	}
	let {
		run,
		active,
		live = false,
		depth = 0,
		tokensOverride,
		costOverride,
		turnsOverride,
		expanded = false,
		onToggle,
		rollup = false,
	}: Props = $props();

	const StatusIcon = $derived.by(() => {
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

	// Per-row numbers, with override hooks for loop rollup. The override
	// is consulted *before* meta — a `RunListItem` rendering an
	// orchestrator row with rollup totals must win over the orchestrator
	// run's own (much smaller) numbers.
	const tokensIn = $derived(
		tokensOverride !== undefined && tokensOverride !== null
			? tokensOverride.in
			: typeof meta.tokens_in === "number"
				? (meta.tokens_in as number)
				: null,
	);
	const tokensOut = $derived(
		tokensOverride !== undefined && tokensOverride !== null
			? tokensOverride.out
			: typeof meta.tokens_out === "number"
				? (meta.tokens_out as number)
				: null,
	);
	const cost = $derived(
		costOverride !== undefined && costOverride !== null
			? costOverride
			: typeof meta.cost_usd === "number"
				? (meta.cost_usd as number)
				: null,
	);
	const turns = $derived(
		turnsOverride !== undefined && turnsOverride !== null
			? turnsOverride
			: typeof meta.n_turns === "number"
				? (meta.n_turns as number)
				: null,
	);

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

	// Token formatter — under 10k shows raw int, then "1.2k", "12k",
	// "100k", "1.0M". Tabular nums in the CSS keep widths consistent.
	function fmtTokens(n: number): string {
		if (n < 1000) return String(n);
		if (n < 10_000) return `${(n / 1000).toFixed(1)}k`;
		if (n < 1_000_000) return `${Math.round(n / 1000)}k`;
		return `${(n / 1_000_000).toFixed(1)}M`;
	}

	const tokensCell = $derived.by(() => {
		if (tokensIn === null && tokensOut === null) return "—";
		const sum = (tokensIn ?? 0) + (tokensOut ?? 0);
		return fmtTokens(sum);
	});
	const costCell = $derived.by(() => {
		if (cost === null) return "—";
		if (cost < 0.0001 && cost > 0) return "<$0.0001";
		return `$${cost.toFixed(4)}`;
	});
	const turnsCell = $derived.by(() => {
		if (turns === null) return "—";
		return String(turns);
	});

	function onClick() {
		// A single click on the row does both: focus the run in the
		// inspector AND (when this row is the top-level of a loop)
		// toggle the loop's expansion. The chevron is a passive visual
		// indicator — it shares the row's click target rather than
		// owning its own. This matches the user's mental model: the
		// row IS the affordance, the chevron just tells you it expands.
		ui.focused = {
			kind: "run",
			id: run.run_id,
			session_id: run.session_id,
			workspace: run.workspace,
		};
		onToggle?.();
	}

	function onRowKeydown(e: KeyboardEvent) {
		// `<div role="button">` doesn't get the native Space/Enter
		// activation, so wire it explicitly. Mirrors what the browser
		// does for `<button>` and matches WAI-ARIA practice. Same
		// dual-action behavior as the click handler.
		if (e.key === "Enter" || e.key === " ") {
			e.preventDefault();
			onClick();
		}
	}
</script>

<!-- The row is a div-with-button-role rather than a real <button>
     because the chevron toggle (when present) is itself a real
     <button>, and a <button> inside a <button> is invalid HTML and
     emits hydration warnings under SSR. The role + tabindex +
     keydown handler give the row the same a11y surface a real
     button would have. -->
<div
	role="button"
	tabindex="0"
	onclick={onClick}
	onkeydown={onRowKeydown}
	class="dash-runrow"
	class:active
	data-testid="run-row"
	data-run-id={run.run_id}
	data-depth={depth}
	data-rollup={rollup ? "true" : undefined}
>
	<span class="rail" aria-hidden="true"></span>
	{#if onToggle}
		<!-- Loop parent row: the chevron is a passive indicator that the
		     row expands. The row's own click handler does both
		     focus + toggle, so the chevron doesn't need its own hit
		     target. data-testid stays so e2e can still query it. -->
		<span class="icon toggle" data-testid="run-row-toggle" aria-hidden="true">
			{#if expanded}
				<ChevronDown style="width: 10px; height: 10px; color: var(--text-secondary);" />
			{:else}
				<ChevronRight style="width: 10px; height: 10px; color: var(--text-secondary);" />
			{/if}
		</span>
	{:else}
		<span class="icon"><StatusIcon style="color: {iconColor}; width: 12px; height: 12px;" /></span>
	{/if}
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
	<span class="tokens" title="Total tokens (in + out)">{tokensCell}</span>
	<span class="cost" title="Total cost in USD">{costCell}</span>
	<span class="turns" title="Number of turns">{turnsCell}</span>
	<span class="age">{run.started_ns ? timeago(run.started_ns) : ""}</span>
</div>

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
	/* Toggle button looks identical to the static .icon span when not
	   hovered — same grid cell, same alignment. The hover state is the
	   only difference, so the orchestrator row reads as a normal row
	   that happens to have a clickable chevron. */
	.icon.toggle {
		background: transparent;
		border: 0;
		padding: 0;
		cursor: pointer;
		display: flex;
		align-items: center;
		justify-content: center;
	}
	.icon.toggle:hover :global(svg) { color: var(--text-primary) !important; }
	.icon.toggle:focus-visible {
		outline: 1px solid var(--accent);
		outline-offset: 1px;
	}
</style>
