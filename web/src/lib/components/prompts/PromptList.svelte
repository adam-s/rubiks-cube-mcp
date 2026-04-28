<script lang="ts">
	import type { PromptListItem, RecentRun } from "$lib/api";
	import { runsForPrompt, versionStats, rollupStats, formatStatsChip } from "$lib/derive/promptStats";
	import { ui } from "$lib/stores/ui.svelte";
	import { cn } from "$lib/utils";

	interface Props {
		prompts: PromptListItem[];
		recentRuns: RecentRun[];
		// The id to render as "active" in the list. The host (PromptsView)
		// computes this from `ui.activePromptId ?? fallbackPromptId`, where
		// the fallback is derived from the selected run's meta.prompt_id —
		// so a URL-hydrated session with `?run=…` highlights the run's
		// prompt even before the user has explicitly clicked a row.
		// Reading `ui.activePromptId` directly here would miss that case.
		activeId: string | null;
	}
	let { prompts, recentRuns, activeId }: Props = $props();

	// Sort: most-recent-run first, then alphabetical for prompts with no runs.
	const sorted = $derived.by(() => {
		const lastRunNs = new Map<string, number>();
		for (const r of recentRuns) {
			const m = r.meta;
			const pid = typeof m?.prompt_id === "string" ? m.prompt_id : null;
			if (!pid) continue;
			const ts = r.started_ns ?? 0;
			const cur = lastRunNs.get(pid) ?? 0;
			if (ts > cur) lastRunNs.set(pid, ts);
		}
		return [...prompts].sort((a, b) => {
			const ta = lastRunNs.get(a.id) ?? 0;
			const tb = lastRunNs.get(b.id) ?? 0;
			if (ta !== tb) return tb - ta;
			return a.name.localeCompare(b.name);
		});
	});

	function chipFor(promptId: string): string | null {
		const stat = rollupStats(versionStats(runsForPrompt(recentRuns, promptId)));
		return formatStatsChip(stat);
	}

	function pick(id: string) {
		ui.activePromptId = id;
		// Mirror to the right inspector so the run-detail / prompt-detail
		// pairing stays consistent. Without this, clicking a prompt in the
		// center pane wouldn't update the right-rail PromptInspector.
		ui.focused = { kind: "prompt", id };
	}
</script>

<div class="pl" data-testid="prompt-list">
	{#if sorted.length === 0}
		<p class="empty">No prompts yet. Click "+ New" to create one.</p>
	{:else}
		<ul>
			{#each sorted as p (p.id)}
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
						<span class="name truncate">{p.name}</span>
						<span class="meta truncate">{chip ?? "no runs yet"}</span>
					</button>
				</li>
			{/each}
		</ul>
	{/if}
</div>

<style>
	.pl {
		flex: 0 0 240px;
		overflow-y: auto;
		border-right: 1px solid var(--border-soft);
		background: var(--surface-2);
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
		display: flex;
		flex-direction: column;
	}
	.row {
		display: grid;
		grid-template-columns: 2px 1fr;
		grid-template-rows: auto auto;
		grid-template-areas: "rail name" "rail meta";
		align-items: center;
		column-gap: 8px;
		row-gap: 0;
		width: 100%;
		padding: 5px 10px;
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
		height: 24px;
		background: transparent;
		border-radius: 1px;
	}
	.row.active .rail { background: var(--accent); }
	.row:focus-visible { outline: 1px solid var(--accent); outline-offset: -1px; }
	.name { grid-area: name; font-weight: 500; }
	.meta { grid-area: meta; color: var(--text-muted); font-family: var(--font-mono); font-size: 10px; }
	.truncate { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
</style>
