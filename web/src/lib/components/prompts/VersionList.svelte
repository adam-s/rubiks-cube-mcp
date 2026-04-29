<script lang="ts">
	// Middle pane of the full-page prompts view. Lists every version of
	// the active prompt with select / multi-select-for-diff affordances,
	// plus a "+ new version" footer button that the parent owns.

	import type { Prompt, RecentRun } from "$lib/api";
	import PaneHeader from "$lib/components/prompts/PaneHeader.svelte";
	import { ui } from "$lib/stores/ui.svelte";
	import { timeago } from "$lib/format";
	import { runsForPrompt, versionStats, formatStatsChip } from "$lib/derive/promptStats";
	import { cn } from "$lib/utils";

	interface Props {
		prompt: Prompt | null;
		recentRuns: RecentRun[];
		onNewVersion?: () => void;
	}
	let { prompt, recentRuns, onNewVersion }: Props = $props();

	// Versions sorted newest-first. PromptDetail uses the same convention;
	// reusing it keeps user muscle memory across both call sites (the
	// inspector and the full-page view).
	const versions = $derived(prompt ? [...prompt.versions].sort((a, b) => b.version - a.version) : []);
	const promptRuns = $derived(prompt ? runsForPrompt(recentRuns, prompt.id) : []);
	const stats = $derived(versionStats(promptRuns));

	// Row click is the only selection gesture. It pushes the version onto
	// a 2-slot compare stack (FIFO + toggle-off when re-clicking a slot).
	// `activePromptVersionId` follows the most-recent slot so VersionDetail's
	// Body / Runs panes always have a meaningful single-version focus, while
	// the Diff tab auto-activates when both slots are filled.
	function pick(vid: string) {
		const next = ui.togglePromptsCompare(vid);
		ui.activePromptVersionId = next[1] ?? next[0] ?? null;
	}

	function isCompared(vid: string): boolean {
		const [a, b] = ui.promptsCompareIds;
		return a === vid || b === vid;
	}
</script>

<div class="vl" data-testid="version-list">
	<PaneHeader
		crumbs={[prompt?.name ?? "no prompt", `${versions.length} version${versions.length === 1 ? "" : "s"}`]}
		actionLabel={prompt ? "+ new version" : undefined}
		onAction={onNewVersion}
		testid="version-list-header"
		actionTestid="version-list-new"
	/>

	<ul data-testid="version-list-rows">
		{#if !prompt}
			<li class="empty-row">Pick a prompt to see versions.</li>
		{:else}
			{#each versions as v (v.id)}
				{@const isHead = v.id === prompt.head_version_id}
				{@const chip = formatStatsChip(stats.get(v.id) ?? { n: 0, solved: 0, cost: 0, costN: 0 })}
				<li>
					<button
						type="button"
						class={cn("v-row", isCompared(v.id) && "on")}
						onclick={() => pick(v.id)}
						data-testid="version-row"
						data-version-id={v.id}
						aria-pressed={isCompared(v.id)}
					>
						<span class="v-id">v{v.version}{isHead ? " (head)" : ""}</span>
						<span class="v-chip truncate">{chip ?? ""}</span>
						<span class="v-time">{timeago(v.created_ns)}</span>
					</button>
				</li>
			{/each}
		{/if}
	</ul>

</div>

<style>
	.vl {
		flex: 1 1 auto;
		display: flex;
		flex-direction: column;
		min-height: 0;
		overflow: hidden;
	}
	ul {
		flex: 1 1 auto;
		overflow-y: auto;
		list-style: none;
		margin: 0;
		padding: 4px 0;
		display: flex;
		flex-direction: column;
		gap: 1px;
	}
	.v-row {
		display: grid;
		grid-template-columns: auto 1fr auto;
		align-items: center;
		gap: 8px;
		width: 100%;
		padding: 5px 12px;
		background: transparent;
		border: 0;
		text-align: left;
		cursor: pointer;
		color: var(--text-primary);
		font-size: 11px;
	}
	.v-row:hover { background: var(--surface-3); }
	.v-row.on { background: var(--surface-3); }
	.v-id { font-weight: 500; }
	.v-chip { color: var(--text-muted); font-size: 10px; }
	.v-time { color: var(--text-muted); font-size: 10px; }
	.empty-row {
		padding: 8px 12px;
		color: var(--text-muted);
		font-family: var(--font-mono);
		font-size: 11px;
	}
	.truncate { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
</style>
