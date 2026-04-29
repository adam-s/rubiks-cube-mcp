<script lang="ts">
	import type { PromptListItem, RecentRun } from "$lib/api";
	import { rollupStats, versionStats, runsForPrompt, formatStatsChip } from "$lib/derive/promptStats";
	import { ui } from "$lib/stores/ui.svelte";
	import { cn } from "$lib/utils";

	interface Props {
		prompts: PromptListItem[];
		recentRuns: RecentRun[];
		// The id to render as "active" in the list. Owner (PromptsView)
		// resolves this from `ui.activePromptId ?? fallbackPromptId`,
		// where the fallback is derived from the selected run's
		// meta.prompt_id — so a URL-hydrated session with `?run=…`
		// highlights the run's prompt before any explicit click.
		activeId: string | null;
	}
	let { prompts, recentRuns, activeId }: Props = $props();

	function chipFor(promptId: string): string | null {
		return formatStatsChip(rollupStats(versionStats(runsForPrompt(recentRuns, promptId))));
	}

	function pick(id: string) {
		ui.activePromptId = id;
		// Mirror to focused so keyboard / inspector layers stay coherent;
		// also matches existing PromptList behaviour from before the refactor.
		ui.focused = { kind: "prompt", id };
	}
</script>

<div class="pl" data-testid="prompt-list">
	{#if prompts.length === 0}
		<p class="empty">No prompts yet. Click "+ New" to create one.</p>
	{:else}
		<ul>
			{#each prompts as p (p.id)}
				{@const chip = chipFor(p.id)}
				<li>
					<button
						type="button"
						class={cn("row", activeId === p.id && "active")}
						onclick={() => pick(p.id)}
						data-testid="prompt-list-row"
						data-prompt-id={p.id}
					>
						<span class="rail" aria-hidden="true"></span>
						<span class="name truncate" data-testid="prompt-list-name-{p.id}">{p.name}</span>
						<span class="meta truncate">{chip ?? "no runs yet"}</span>
						{#if p.tags && p.tags.length > 0}
							<span class="tags truncate" aria-label="tags">
								{#each p.tags as t (t)}<span class="tag">#{t}</span>{/each}
							</span>
						{/if}
					</button>
				</li>
			{/each}
		</ul>
	{/if}
</div>

<style>
	.pl {
		flex: 1 1 auto;
		display: flex;
		flex-direction: column;
		min-height: 0;
		overflow: hidden;
	}
	.empty {
		padding: 12px;
		color: var(--text-muted);
		font-size: 11px;
	}
	ul {
		list-style: none;
		margin: 0;
		padding: 4px 0;
		flex: 1 1 auto;
		overflow-y: auto;
		display: flex;
		flex-direction: column;
	}
	.row {
		display: grid;
		grid-template-columns: 2px 1fr;
		grid-template-areas: "rail name" "rail meta" "rail tags";
		align-items: center;
		column-gap: 8px;
		row-gap: 0;
		width: 100%;
		padding: 6px 10px;
		background: transparent;
		border: 0;
		text-align: left;
		cursor: pointer;
		color: var(--text-primary);
		font-family: var(--font-sans);
		font-size: 11.5px;
		transition: background 80ms ease-out;
	}
	.row:hover { background: var(--surface-3); }
	.row.active { background: var(--surface-3); }
	.row .rail {
		grid-area: rail;
		width: 2px;
		height: 100%;
		min-height: 24px;
		background: transparent;
		border-radius: 1px;
	}
	.row.active .rail { background: var(--accent); }
	.row:focus-visible { outline: 1px solid var(--accent); outline-offset: -1px; }
	.name { grid-area: name; font-weight: 500; }
	.meta { grid-area: meta; color: var(--text-muted); font-family: var(--font-mono); font-size: 10px; }
	.tags { grid-area: tags; display: flex; flex-wrap: wrap; gap: 3px; margin-top: 2px; }
	.tag {
		font-family: var(--font-mono);
		font-size: 9.5px;
		color: var(--text-muted);
		background: var(--surface-3);
		border: 1px solid var(--border-soft);
		border-radius: 3px;
		padding: 0 4px;
	}
	.truncate { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
</style>
