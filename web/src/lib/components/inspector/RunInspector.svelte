<script lang="ts">
	import type { RunSummaryDetail } from "$lib/api";
	import { runStore } from "$lib/assets/RunStore";
	import { ui } from "$lib/stores/ui.svelte";
	import { timeago } from "$lib/format";
	import RunNotes from "./RunNotes.svelte";

	interface Props {
		run_id: string;
		workspace: string;
		session_id: string;
	}
	let { run_id, workspace, session_id }: Props = $props();

	let summary = $state<RunSummaryDetail | null>(null);
	let error = $state<string | null>(null);

	$effect(() => {
		summary = null;
		error = null;
		const id = run_id;
		const ws = workspace;
		const s = session_id;
		let cancelled = false;
		runStore.summary(id, { workspace: ws, session: s })
			.then((r) => { if (!cancelled) summary = r; })
			.catch((e) => { if (!cancelled) error = (e as Error).message; });
		return () => { cancelled = true; };
	});

	const live = $derived(ui.activeRuns.has(run_id));
	const cost = $derived(summary ? `$${summary.cost_usd.toFixed(4)}` : "—");

	async function onCancel() {
		try { await runStore.cancel(run_id); } catch { /* ignore */ }
	}
	function onRerun() {
		ui.launchPrefill = { mode: "single" };
		ui.launchDialogOpen = true;
	}
	function onSweep() {
		ui.launchPrefill = { mode: "sweep" };
		ui.launchDialogOpen = true;
	}
	async function onCopyId() {
		try { await navigator.clipboard?.writeText?.(run_id); } catch { /* ignore */ }
	}
	function onOpenJsonl() {
		const url = `/api/workspaces/${encodeURIComponent(workspace)}/sessions/${encodeURIComponent(session_id)}/runs/${encodeURIComponent(run_id)}`;
		window.open(url, "_blank", "noopener");
	}
</script>

<div class="dash-ins" data-testid="run-inspector">
	{#if error}
		<p class="err">{error}</p>
	{:else if !summary}
		<p class="muted">Loading run…</p>
	{:else}
		<div class="head">
			<span class="lbl">RUN</span>
			<span class="status" data-status={live ? "live" : summary.status}>{live ? "live" : summary.status}</span>
		</div>
		<div class="id">{run_id}</div>

		<dl class="grid">
			<dt>provider</dt><dd>{summary.provider ?? "—"}</dd>
			<dt>model</dt><dd>{summary.model ?? "—"}</dd>
			<dt>turns</dt><dd>{summary.turns}</dd>
			<dt>spent</dt><dd>{cost}</dd>
			<dt>tok in/out</dt><dd>{summary.tokens_in}/{summary.tokens_out}</dd>
			<dt>started</dt><dd>{summary.started_ns ? timeago(summary.started_ns) : "—"}</dd>
		</dl>

		<div class="actions" data-testid="run-actions">
			<button type="button" class="act" onclick={onRerun} data-testid="run-act-rerun">Re-run</button>
			<button type="button" class="act" onclick={onSweep} data-testid="run-act-sweep">Sweep…</button>
			{#if live}
				<button type="button" class="act danger" onclick={onCancel} data-testid="run-act-cancel">Cancel</button>
			{/if}
			<button type="button" class="act" onclick={onCopyId} data-testid="run-act-copy">Copy run id</button>
			<button type="button" class="act" onclick={onOpenJsonl} data-testid="run-act-jsonl">Open JSONL</button>
		</div>

		<RunNotes {run_id} {workspace} {session_id} />
	{/if}
</div>
