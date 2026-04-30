<script lang="ts">
	import type { Prompt, RecentRun } from "$lib/api";
	import { promptStore } from "$lib/assets/PromptStore";
	import { runStore } from "$lib/assets/RunStore";
	import { Pill } from "$lib/components/ui/pill";
	import { ui } from "$lib/stores/ui.svelte";
	import { timeago } from "$lib/format";
	import { runsForPrompt, versionStats as deriveVersionStats, formatStatsChip } from "$lib/derive/promptStats";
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

	const promptRuns = $derived.by(() => {
		const pid = prompt?.id;
		if (!pid) return [] as RecentRun[];
		return runsForPrompt(recentRuns, pid);
	});

	const versionStats = $derived(deriveVersionStats(promptRuns));

	function chipFor(vid: string): string | null {
		const s = versionStats.get(vid);
		if (!s) return null;
		return formatStatsChip(s);
	}

	function onVersionClick(e: MouseEvent, vid: string) {
		const multi = e.metaKey || e.ctrlKey || e.shiftKey;
		if (multi) {
			e.preventDefault();
			const ids = new Set(compareIds);
			if (ids.has(vid)) ids.delete(vid);
			else ids.add(vid);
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
		ui.openWizard({ promptId: prompt.id, promptVersionId: selected.id });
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
			// Sweep both hub buckets — a deleted prompt could be the
			// active selection on either side.
			ui.clearPromptId(id);
			ui.focused = null;
			ui.bumpReload();
		} catch (e) {
			deleteError = (e as Error).message;
		}
	}
</script>

<div class="dash-ins" data-testid="prompt-inspector">
	{#if error}
		<p class="err">{error}</p>
	{:else if !prompt || !selected}
		<p class="muted">Loading prompt…</p>
	{:else}
		<div class="head">
			<span class="lbl">PROMPT</span>
			<span class="evname">{prompt.name}</span>
			{#if selected.id === headVersion?.id}
				<Pill label="head" />
			{/if}
		</div>
		<div class="id">v{selected.version} of {versions.length} · {timeago(selected.created_ns)}</div>

		<div>
			<div class="block-lbl">
				<span>versions</span>
				{#if versions.length >= 2}
					<span class="hint">⌘-click to compare</span>
				{/if}
			</div>
			<ul class="versions" data-testid="version-list">
				{#each versions as v (v.id)}
					{@const chip = chipFor(v.id)}
					{@const inCompare = compareIds.includes(v.id)}
					{@const isHead = v.id === headVersion?.id}
					{@const isSelected = v.id === selectedVersionId && !inCompare}
					<li>
						<button
							type="button"
							class="vrow"
							class:selected={isSelected}
							class:in-compare={inCompare}
							onclick={(e) => onVersionClick(e, v.id)}
							data-testid="version-row"
							data-version-id={v.id}
							data-in-compare={inCompare}
						>
							<span class="vlbl">v{v.version}{isHead ? " head" : ""}</span>
							<span class="vchip" data-testid="version-chip">{chip ?? ""}</span>
							<span class="vtime">{timeago(v.created_ns)}</span>
						</button>
					</li>
				{/each}
			</ul>
		</div>

		<div>
			<div class="block-lbl">body</div>
			<pre class="mono">{selected.body}</pre>
		</div>

		<div class="actions" data-testid="prompt-actions">
			<div class="action-group primary" aria-label="Prompt launch actions">
				<button type="button" class="act" onclick={useInNewRun} data-testid="use-in-run-btn">Use in new run</button>
				<button type="button" class="act" onclick={() => (versionDialogOpen = true)} data-testid="new-version-btn">+ New version</button>
			</div>
			<div class="action-group utility" aria-label="Prompt utility actions">
				<button
					type="button"
					class="act"
					onclick={openCompare}
					disabled={!compareReady}
					data-testid="compare-btn"
				>{compareReady ? `Compare v${compareLeft?.version} vs v${compareRight?.version}` : "Compare (select 2)"}</button>
			</div>
			<div class="action-group destructive" aria-label="Prompt destructive actions">
				<button
					type="button"
					class="act danger"
					onclick={onDelete}
					onblur={disarmDelete}
					data-testid="prompt-delete-btn"
					data-armed={deleteArmed}
				>{deleteArmed ? "Click again to confirm" : "Delete prompt"}</button>
			</div>
			{#if deleteError}<span class="err" data-testid="prompt-delete-error">{deleteError}</span>{/if}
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

<style>
	/* Versions list — compact 3-column rows that match the inspector's
	   mono/density tone. Selected row gets a soft fill; compare-staged
	   rows get an accent ring. Wraps cleanly into the surrounding
	   `dash-ins` flow. */
	.block-lbl {
		display: flex; align-items: baseline; justify-content: space-between; gap: 6px;
	}
	.block-lbl .hint {
		font-family: var(--font-mono);
		font-size: 9.5px; color: var(--text-muted); text-transform: none;
		letter-spacing: 0.02em;
	}
	.versions {
		list-style: none; margin: 0; padding: 0;
		display: grid; gap: 1px;
	}
	.vrow {
		display: grid;
		grid-template-columns: auto 1fr auto;
		align-items: baseline;
		gap: 8px;
		width: 100%;
		padding: 4px 6px;
		background: transparent;
		border: 0;
		border-radius: var(--radius-md);
		color: var(--text-primary);
		text-align: left;
		cursor: pointer;
		font-family: var(--font-mono);
		font-size: 11px;
		font-variant-numeric: tabular-nums slashed-zero;
		transition: background var(--motion-snap) var(--ease-out);
	}
	.vrow:hover { background: var(--surface-3); }
	.vrow.selected { background: var(--accent-soft); }
	.vrow.in-compare {
		outline: 1px solid var(--accent);
		outline-offset: -1px;
	}
	.vrow:focus-visible { outline: 1px solid var(--accent); outline-offset: -1px; }
	.vlbl { color: var(--text-primary); }
	.vchip {
		color: var(--text-muted);
		font-size: 10px;
		min-width: 0;
		overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
	}
	.vtime { color: var(--text-muted); font-size: 10px; }
</style>
