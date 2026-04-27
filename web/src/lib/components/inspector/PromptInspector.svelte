<script lang="ts">
	import type { Prompt, RecentRun } from "$lib/api";
	import { promptStore } from "$lib/assets/PromptStore";
	import { runStore } from "$lib/assets/RunStore";
	import { Badge } from "$lib/components/ui/badge";
	import { Button } from "$lib/components/ui/button";
	import { ui } from "$lib/stores/ui.svelte";
	import { timeago } from "$lib/format";
	// eslint-disable-next-line @typescript-eslint/no-explicit-any
	let NewVersionDialog = $state<any>(null);
	// eslint-disable-next-line @typescript-eslint/no-explicit-any
	let VersionCompareDialog = $state<any>(null);

	interface Props {
		prompt_id: string;
		workspace: string;
	}
	let { prompt_id, workspace }: Props = $props();

	let prompt = $state<Prompt | null>(null);
	let error = $state<string | null>(null);
	let selectedVersionId = $state<string | null>(null);
	let showAll = $state(false);
	let versionDialogOpen = $state(false);
	let compareOpen = $state(false);
	let reload = $state(0);
	let recentRuns = $state<RecentRun[]>([]);
	let compareIds = $state<string[]>([]);

	$effect(() => {
		if (versionDialogOpen && !NewVersionDialog) {
			import("$lib/components/library/NewVersionDialog.svelte").then((m) => (NewVersionDialog = m.default));
		}
	});

	$effect(() => {
		if (compareOpen && !VersionCompareDialog) {
			import("$lib/components/library/VersionCompareDialog.svelte").then((m) => (VersionCompareDialog = m.default));
		}
	});

	$effect(() => {
		const id = prompt_id;
		const ws = workspace;
		void reload;
		let cancelled = false;
		promptStore.get(id, { workspace: ws })
			.then((r) => {
				if (cancelled) return;
				prompt = r;
				selectedVersionId = r.head_version_id;
			})
			.catch((e) => { if (!cancelled) error = (e as Error).message; });
		runStore.recent(ws, 200)
			.then((rr) => { if (!cancelled) recentRuns = rr; })
			.catch((e) => { console.error("PromptInspector: failed to load recent runs", e); });
		return () => { cancelled = true; };
	});

	const versions = $derived(prompt ? [...prompt.versions].sort((a, b) => b.version - a.version) : []);
	const selected = $derived(versions.find((v) => v.id === selectedVersionId) ?? versions[0] ?? null);
	const headVersion = $derived(versions.find((v) => v.id === prompt?.head_version_id) ?? null);
	const bodyPreview = $derived.by(() => {
		if (!selected) return "";
		if (showAll || selected.body.length < 400) return selected.body;
		return selected.body.slice(0, 400) + "…";
	});

	const promptRuns = $derived.by(() => {
		const pid = prompt?.id;
		if (!pid) return [] as RecentRun[];
		return recentRuns.filter((r) => {
			const m = r.meta;
			return typeof m?.prompt_id === "string" && m.prompt_id === pid;
		});
	});

	const versionStats = $derived.by(() => {
		const map = new Map<string, { n: number; solved: number; cost: number; costN: number }>();
		for (const r of promptRuns) {
			const m = r.meta;
			const vid = typeof m?.prompt_version_id === "string" ? m.prompt_version_id : null;
			if (!vid) continue;
			const e = map.get(vid) ?? { n: 0, solved: 0, cost: 0, costN: 0 };
			e.n++;
			if (r.status === "solved") e.solved++;
			if (typeof m?.cost_usd === "number") { e.cost += m.cost_usd as number; e.costN++; }
			map.set(vid, e);
		}
		return map;
	});

	function chipFor(vid: string): string | null {
		const s = versionStats.get(vid);
		if (!s || s.n === 0) return null;
		const pct = Math.round((s.solved / s.n) * 100);
		const avg = s.costN === 0 ? 0 : s.cost / s.costN;
		const avgStr = avg === 0 ? "" : avg < 0.01 ? ` · avg $${avg.toFixed(4)}` : ` · avg $${avg.toFixed(3)}`;
		return `${s.n} run${s.n === 1 ? "" : "s"} · ${pct}% solved${avgStr}`;
	}

	function onVersionClick(e: MouseEvent, vid: string) {
		const multi = e.metaKey || e.ctrlKey || e.shiftKey;
		if (multi) {
			e.preventDefault();
			const ids = new Set(compareIds);
			if (ids.has(vid)) ids.delete(vid);
			else ids.add(vid);
			// Cap at 2 — drop the oldest selection.
			let arr = [...ids];
			if (arr.length > 2) arr = arr.slice(arr.length - 2);
			compareIds = arr;
		} else {
			selectedVersionId = vid;
			compareIds = [];
		}
	}

	const compareReady = $derived(compareIds.length === 2);
	const compareLeft = $derived(compareReady ? versions.find((v) => v.id === compareIds[0]) ?? null : null);
	const compareRight = $derived(compareReady ? versions.find((v) => v.id === compareIds[1]) ?? null : null);

	function openCompare() {
		if (!compareReady) return;
		compareOpen = true;
	}

	function useInNewRun() {
		if (!prompt || !selected) return;
		ui.launchPrefill = { prompt_id: prompt.id, prompt_version_id: selected.id, mode: "single" };
		ui.launchDialogOpen = true;
	}

	function onNewVersion(p: typeof prompt) {
		if (p) prompt = p;
		reload += 1;
	}

	let deleteArmed = $state(false);
	let deleteTimer: ReturnType<typeof setTimeout> | null = null;
	let deleteError = $state<string | null>(null);

	function disarmDelete() {
		deleteArmed = false;
		if (deleteTimer) { clearTimeout(deleteTimer); deleteTimer = null; }
	}

	async function onDelete() {
		if (!prompt) return;
		if (!deleteArmed) {
			deleteArmed = true;
			deleteError = null;
			deleteTimer = setTimeout(disarmDelete, 4000);
			return;
		}
		disarmDelete();
		const id = prompt.id;
		try {
			await promptStore.delete(id, { workspace });
			ui.focused = null;
			ui.bumpReload();
		} catch (e) {
			deleteError = (e as Error).message;
		}
	}
</script>

<div class="grid gap-3 p-3 text-xs" data-testid="prompt-inspector">
	{#if error}
		<p class="text-destructive">{error}</p>
	{:else if !prompt || !selected}
		<p class="text-muted-foreground">Loading prompt…</p>
	{:else}
		<div class="grid gap-1">
			<div class="text-muted-foreground uppercase tracking-wide">Prompt</div>
			<div class="font-medium truncate">{prompt.name}</div>
			<div class="text-muted-foreground">
				v{selected.version} of {versions.length} · {timeago(selected.created_ns)}
			</div>
			{#if selected.tags?.length}
				<div class="flex flex-wrap gap-1">
					{#each selected.tags as t (t)}<Badge variant="outline">{t}</Badge>{/each}
				</div>
			{/if}
		</div>

		<div class="grid gap-1">
			<div class="flex items-center justify-between">
				<span class="text-muted-foreground uppercase tracking-wide">Versions</span>
				{#if versions.length >= 2}
					<span class="text-muted-foreground text-[10px]">⌘-click to compare</span>
				{/if}
			</div>
			<ul class="grid gap-0.5" data-testid="version-list">
				{#each versions as v (v.id)}
					{@const chip = chipFor(v.id)}
					{@const inCompare = compareIds.includes(v.id)}
					<li>
						<button
							type="button"
							class="grid w-full grid-cols-[auto_1fr_auto] items-center gap-2 rounded-md px-2 py-1 text-left hover:bg-muted"
							class:bg-muted={v.id === selectedVersionId && !inCompare}
							class:ring-2={inCompare}
							class:ring-primary={inCompare}
							onclick={(e) => onVersionClick(e, v.id)}
							data-testid="version-row"
							data-version-id={v.id}
							data-in-compare={inCompare}
						>
							<span>v{v.version}{v.id === headVersion?.id ? " (head)" : ""}</span>
							<span class="text-muted-foreground truncate text-[10px]" data-testid="version-chip">{chip ?? ""}</span>
							<span class="text-muted-foreground text-[10px]">{timeago(v.created_ns)}</span>
						</button>
					</li>
				{/each}
			</ul>
		</div>

		<div class="grid gap-1">
			<div class="text-muted-foreground uppercase tracking-wide">Body</div>
			<pre class="border-border bg-background max-h-48 overflow-auto whitespace-pre-wrap rounded-md border p-2 font-mono text-[10px]">{bodyPreview}</pre>
			{#if selected.body.length >= 400}
				<button
					type="button"
					class="text-primary text-left underline"
					onclick={() => (showAll = !showAll)}
				>{showAll ? "show less" : "show all"}</button>
			{/if}
		</div>

		<div class="flex flex-col gap-1.5">
			<Button variant="outline" size="sm" onclick={() => (versionDialogOpen = true)} data-testid="new-version-btn">+ New version</Button>
			<Button
				variant="outline"
				size="sm"
				onclick={openCompare}
				disabled={!compareReady}
				data-testid="compare-btn"
			>{compareReady ? `Compare v${compareLeft?.version} vs v${compareRight?.version}` : "Compare (select 2)"}</Button>
			<Button variant="outline" size="sm" onclick={useInNewRun} data-testid="use-in-run-btn">Use in new run</Button>
			<Button
				variant="outline"
				size="sm"
				onclick={onDelete}
				onblur={disarmDelete}
				class="text-destructive hover:text-destructive"
				data-testid="prompt-delete-btn"
				data-armed={deleteArmed}
			>{deleteArmed ? "Click again to confirm" : "Delete prompt"}</Button>
			{#if deleteError}<p class="text-destructive" data-testid="prompt-delete-error">{deleteError}</p>{/if}
		</div>
	{/if}
</div>

{#if prompt && NewVersionDialog}
	<NewVersionDialog
		bind:open={versionDialogOpen}
		setOpen={(v: boolean) => (versionDialogOpen = v)}
		promptId={prompt.id}
		initialBody={selected?.body ?? ""}
		onCreated={onNewVersion}
	/>
{/if}

{#if compareReady && compareLeft && compareRight && VersionCompareDialog}
	<VersionCompareDialog
		bind:open={compareOpen}
		setOpen={(v: boolean) => (compareOpen = v)}
		left={compareLeft}
		right={compareRight}
		runs={promptRuns}
	/>
{/if}
