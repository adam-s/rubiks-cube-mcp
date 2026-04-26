<script lang="ts">
	import { getRunSummary, cancelRun, type RunSummaryDetail } from "$lib/api";
	import { Badge } from "$lib/components/ui/badge";
	import { Button } from "$lib/components/ui/button";
	import { ui } from "$lib/stores/ui.svelte";
	import { timeago } from "$lib/format";

	interface Props {
		run_id: string;
		project: string;
		session_id: string;
	}
	let { run_id, project, session_id }: Props = $props();

	let summary = $state<RunSummaryDetail | null>(null);
	let error = $state<string | null>(null);

	$effect(() => {
		summary = null;
		error = null;
		const id = run_id;
		const p = project;
		const s = session_id;
		let cancelled = false;
		getRunSummary(p, s, id)
			.then((r) => { if (!cancelled) summary = r; })
			.catch((e) => { if (!cancelled) error = (e as Error).message; });
		return () => { cancelled = true; };
	});

	const live = $derived(ui.activeRuns.has(run_id));
	const cost = $derived(summary ? `$${summary.cost_usd.toFixed(4)}` : "—");

	async function onCancel() {
		try { await cancelRun(run_id); } catch { /* ignore */ }
	}
</script>

<div class="grid gap-3 p-3 text-xs" data-testid="run-inspector">
	{#if error}
		<p class="text-destructive">{error}</p>
	{:else if !summary}
		<p class="text-muted-foreground">Loading run…</p>
	{:else}
		<div class="grid gap-1.5">
			<div class="flex items-center gap-2">
				<span class="text-muted-foreground uppercase tracking-wide">Run</span>
				{#if live}
					<Badge variant="default">live</Badge>
				{:else}
					<Badge variant="secondary">{summary.status}</Badge>
				{/if}
			</div>
			<div class="font-mono text-[10px] text-muted-foreground truncate">{run_id}</div>
		</div>

		<div class="grid grid-cols-2 gap-2">
			<div>
				<div class="text-muted-foreground uppercase tracking-wide">Provider</div>
				<div class="font-mono">{summary.provider ?? "—"}</div>
			</div>
			<div>
				<div class="text-muted-foreground uppercase tracking-wide">Model</div>
				<div class="font-mono">{summary.model ?? "—"}</div>
			</div>
			<div>
				<div class="text-muted-foreground uppercase tracking-wide">Turns</div>
				<div>{summary.turns}</div>
			</div>
			<div>
				<div class="text-muted-foreground uppercase tracking-wide">Spent</div>
				<div>{cost}</div>
			</div>
			<div>
				<div class="text-muted-foreground uppercase tracking-wide">Tokens in/out</div>
				<div>{summary.tokens_in}/{summary.tokens_out}</div>
			</div>
			<div>
				<div class="text-muted-foreground uppercase tracking-wide">Started</div>
				<div>{summary.started_ns ? timeago(summary.started_ns) : "—"}</div>
			</div>
		</div>

		<div class="flex flex-col gap-1.5">
			{#if live}
				<Button variant="destructive" size="sm" onclick={onCancel}>Cancel run</Button>
			{:else}
				<Button variant="outline" size="sm" disabled>Run again (Slice 2)</Button>
			{/if}
		</div>
	{/if}
</div>
