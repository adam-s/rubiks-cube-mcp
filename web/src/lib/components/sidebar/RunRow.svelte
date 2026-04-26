<script lang="ts">
	import type { RecentRun } from "$lib/api";
	import { Badge } from "$lib/components/ui/badge";
	import { timeago } from "$lib/format";
	import { cn } from "$lib/utils";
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
	const iconClass = $derived.by(() => {
		if (live) return "text-yellow-500 animate-spin";
		if (run.status === "solved") return "text-green-500";
		if (run.status === "error") return "text-destructive";
		return "text-muted-foreground";
	});

	const meta = $derived((run as unknown as { meta?: Record<string, unknown> }).meta ?? {});
	const provider = $derived(typeof meta.provider === "string" ? meta.provider : null);
	const model = $derived(typeof meta.model === "string" ? meta.model : null);
	const agentName = $derived(typeof meta.agent_name === "string" ? meta.agent_name : "agent");
	const promptLabel = $derived.by(() => {
		const v = meta.prompt_version;
		if (typeof v === "number") return `v${v}`;
		return null;
	});

	function onClick() {
		ui.focused = {
			kind: "run",
			id: run.run_id,
			session_id: run.session_id,
			project: run.project,
		};
	}
</script>

<button
	type="button"
	onclick={onClick}
	class={cn(
		"flex w-full flex-col gap-0.5 rounded-md px-2 py-1.5 text-left text-xs hover:bg-accent",
		active && "bg-accent text-accent-foreground"
	)}
	data-testid="run-row"
	data-run-id={run.run_id}
>
	<span class="flex items-center gap-1.5">
		<Icon class={cn("h-3.5 w-3.5 shrink-0", iconClass)} />
		<span class="truncate font-medium">{agentName}</span>
		{#if promptLabel}
			<span class="text-muted-foreground">{promptLabel}</span>
		{/if}
		{#if live}
			<span class="ml-auto inline-block h-1.5 w-1.5 rounded-full bg-green-500" aria-label="live"></span>
		{/if}
	</span>
	<span class="flex items-center gap-1.5 text-muted-foreground">
		{#if provider}
			<Badge variant="outline" class="px-1 py-0 font-mono text-[10px]">{provider}{model ? `/${model}` : ""}</Badge>
		{/if}
		<span class="ml-auto tabular-nums">{run.started_ns ? timeago(run.started_ns) : "—"}</span>
	</span>
</button>
