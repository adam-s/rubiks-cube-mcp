<script lang="ts">
	// Middle pane of the full-page prompts view.
	//
	// Unified state model — diff is live `base ⇄ active`:
	//   • activePromptVersionId  = "to" side of any diff. Drives Body tab,
	//                              + new run, and one side of the diff.
	//   • compareBaseId          = "from" side of any diff. Single nullable
	//                              id, set by clicking a row's diff button.
	//   • Diff renders iff base is set AND base !== active.
	//
	// Two gestures, two channels:
	//   • Click row body  → set active. Diff (if open) updates on the
	//                       fly because active is one side of it. Pure
	//                       navigation.
	//   • Click "diff"    → toggle base = this row. Sets vdTab=diff so
	//                       the user lands on the diff they just opened.

	import type { Prompt, RecentRun } from "$lib/api";
	import PaneHeader from "$lib/components/prompts/PaneHeader.svelte";
	import { ui } from "$lib/stores/ui.svelte";
	import { timeago } from "$lib/format";
	import { runsForPrompt, versionStats, formatStatsParts } from "$lib/derive/promptStats";
	import { cn } from "$lib/utils";
	import { Pill } from "$lib/components/ui/pill";
	import { StatsLine } from "$lib/components/ui/stats-line";

	interface Props {
		prompt: Prompt | null;
		recentRuns: RecentRun[];
		onNewVersion?: () => void;
	}
	let { prompt, recentRuns, onNewVersion }: Props = $props();

	const versions = $derived(prompt ? [...prompt.versions].sort((a, b) => b.version - a.version) : []);
	const promptRuns = $derived(prompt ? runsForPrompt(recentRuns, prompt.id) : []);
	const stats = $derived(versionStats(promptRuns));

	// Versions that were authored by an evolution loop. We detect them
	// by joining against `recentRuns`: any version that has at least
	// one run with `meta.loop_id` set was created by a loop iteration.
	// (We deliberately don't store this on the PromptVersion record —
	// "auto" is a UI lens, not a data fact.)
	const autoVersionIds = $derived.by<Set<string>>(() => {
		const out = new Set<string>();
		if (!prompt) return out;
		for (const r of promptRuns) {
			const m = r.meta;
			if (m && typeof m.loop_id === "string") {
				const vid = typeof m.prompt_version_id === "string" ? m.prompt_version_id : null;
				if (vid) out.add(vid);
			}
		}
		return out;
	});

	function evolveFromVersion() {
		if (!prompt) return;
		const ws = ui.selectedWorkspaceId;
		if (!ws) return;
		ui.evolvePrefill = { workspace: ws, prompt_id: prompt.id, prompt_name: prompt.name };
		ui.evolveDialogOpen = true;
	}

	type CompareRole = "idle" | "base-only" | "from" | "to";

	const baseVersion = $derived.by(() => {
		const id = ui.compareBaseId;
		return id ? versions.find((v) => v.id === id) ?? null : null;
	});
	const activeVersion = $derived.by(() => {
		const id = ui.activePromptVersionId;
		return id ? versions.find((v) => v.id === id) ?? null : null;
	});
	const diffLive = $derived(
		baseVersion !== null && activeVersion !== null && baseVersion.id !== activeVersion.id,
	);

	function compareRole(vid: string): CompareRole {
		if (ui.vdTab !== "diff") return "idle";
		const isBase = baseVersion?.id === vid;
		const isActive = activeVersion?.id === vid;
		if (!diffLive) return isBase ? "base-only" : "idle";
		if (!isBase && !isActive) return "idle";
		const fromId =
			(baseVersion!.version <= activeVersion!.version) ? baseVersion!.id : activeVersion!.id;
		return vid === fromId ? "from" : "to";
	}

	function view(vid: string) {
		ui.activePromptVersionId = vid;
	}

	function toggleBase(vid: string) {
		if (ui.compareBaseId === vid) {
			ui.compareBaseId = null;
			ui.vdTab = "body";
			return;
		}
		if (ui.activePromptVersionId === vid) return;
		ui.compareBaseId = vid;
		ui.vdTab = "diff";
	}

	function diffTitle(role: CompareRole, vid: string): string {
		if (role === "from" || role === "to" || role === "base-only") return "Click to clear comparison";
		if (ui.activePromptVersionId === vid) {
			return "Viewing this version — pick a different version to compare against";
		}
		const a = activeVersion;
		return a ? `Compare with v${a.version}` : "Compare against the version you're viewing";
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

	{#if prompt}
		<div class="vl-actions">
			<button
				type="button"
				class="vl-evolve"
				onclick={evolveFromVersion}
				data-testid="version-list-evolve"
				title="Start an evolution loop on this prompt"
			>+ Evolve</button>
		</div>
	{/if}

	{#if !prompt}
		<ul data-testid="version-list-rows">
			<li class="empty-row">Pick a prompt to see versions.</li>
		</ul>
	{:else}
		<!-- Same column-tracks pattern as PromptList: list owns the
		     columns, each row participates via subgrid so peer cells
		     line up across rows. Extra `action` column at the right
		     for the diff button (sized to its widest variant). -->
		<ul class="grid" data-testid="version-list-rows">
			{#each versions as v (v.id)}
				{@const isHead = v.id === prompt.head_version_id}
				{@const isActive = v.id === ui.activePromptVersionId}
				{@const role = compareRole(v.id)}
				{@const s = formatStatsParts(stats.get(v.id) ?? { n: 0, solved: 0, cost: 0, costN: 0 })}
				<li
					class="row"
					class:active={isActive}
					data-testid="version-row"
					data-version-id={v.id}
					data-version-role={isHead ? "head" : "version"}
					data-active={isActive ? "true" : "false"}
					data-compare={role}
				>
					<button
						type="button"
						class="row-body"
						onclick={() => view(v.id)}
						data-testid="version-row-view"
						aria-pressed={isActive}
					>
						<span class="rail" aria-hidden="true"></span>
						<span class="line-1">
							<span class="v-id">v{v.version}</span>
							{#if isHead}
								<Pill label="head" />
							{/if}
							{#if autoVersionIds.has(v.id)}
								<Pill label="auto" />
							{/if}
						</span>
						<StatsLine stats={s} />
						<span class="time">{timeago(v.created_ns)}</span>
					</button>
					<button
						type="button"
						class={cn("cmp", `cmp-${role}`)}
						onclick={() => toggleBase(v.id)}
						disabled={isActive && role === "idle"}
						data-testid="version-row-compare"
						aria-pressed={role !== "idle"}
						title={diffTitle(role, v.id)}
					>diff</button>
				</li>
			{/each}
		</ul>
	{/if}
</div>

<style>
	.vl {
		flex: 1 1 auto;
		display: flex;
		flex-direction: column;
		min-height: 0;
		overflow: hidden;
	}
	.vl-actions {
		display: flex;
		justify-content: flex-end;
		padding: 4px 8px;
		border-bottom: 1px solid var(--border-soft);
	}
	.vl-evolve {
		font-family: var(--font-mono);
		font-size: 10px;
		text-transform: lowercase;
		letter-spacing: 0.04em;
		padding: 2px 8px;
		height: 18px;
		border: 1px solid var(--border-soft);
		border-radius: 3px;
		background: transparent;
		color: var(--text-secondary);
		cursor: pointer;
	}
	.vl-evolve:hover {
		color: var(--accent);
		border-color: var(--accent);
	}
	[data-testid="version-list-rows"] {
		list-style: none;
		margin: 0;
		padding: 4px 0;
	}
	/* Same shared-column-tracks layout as PromptList. The extra
	   `action` column at the very right hosts the diff button, vertically
	   centered across the row's two grid rows. */
	.grid {
		flex: 1 1 auto;
		overflow-y: auto;
		display: grid;
		grid-template-columns:
			[rail] 2px
			[body] minmax(0, 1fr)
			[pct] auto
			[cost] auto
			[stretch] minmax(0, 1fr)
			[time] auto
			[action] auto;
		grid-auto-rows: max-content;
		align-content: start;
		row-gap: 1px;
	}
	.row {
		display: grid;
		grid-template-columns: subgrid;
		grid-column: 1 / -1;
		align-items: stretch;
		transition: background 80ms ease-out;
	}
	.row:hover { background: var(--surface-2); }
	.row.active { background: var(--accent-soft); }

	.row-body {
		display: grid;
		grid-template-columns: subgrid;
		grid-column: rail / time;
		grid-template-rows: auto auto;
		row-gap: 3px;
		column-gap: 12px;
		align-items: center;
		padding: 6px 8px 6px 0;
		background: transparent;
		border: 0;
		text-align: left;
		cursor: pointer;
		color: var(--text-primary);
		font-size: 11px;
		font-variant-numeric: tabular-nums slashed-zero;
	}
	.row-body:focus-visible { outline: 1px solid var(--accent); outline-offset: -1px; }

	.rail {
		grid-column: rail;
		grid-row: 1 / span 2;
		width: 2px;
		align-self: stretch;
		background: transparent;
		border-radius: 0 1px 1px 0;
	}
	.row.active .rail { background: var(--accent); }

	.line-1 {
		grid-column: body / time;
		grid-row: 1;
		display: flex;
		align-items: center;
		gap: 8px;
		min-width: 0;
	}
	.v-id { font-weight: 500; font-family: var(--font-mono); font-size: 11px; }

	.row-body :global(.stats .cell.runs) {
		grid-column: body;
		grid-row: 2;
		text-align: left;
	}
	.row-body :global(.stats .cell.pct) {
		grid-column: pct;
		grid-row: 2;
		justify-self: end;
	}
	.row-body :global(.stats .cell.cost) {
		grid-column: cost;
		grid-row: 2;
		justify-self: end;
	}

	.time {
		grid-column: time;
		grid-row: 2;
		justify-self: end;
		color: var(--text-muted);
		font-family: var(--font-mono);
		font-size: 10px;
		letter-spacing: 0.02em;
		white-space: nowrap;
	}

	/* Diff button lives in its own grid column at the very right edge,
	   spanning both visual rows so it sits vertically centered. Idle is
	   invisible until the row is hovered or focused; once toggled on it
	   persists, colored by its role. */
	.cmp {
		grid-column: action;
		grid-row: 1 / span 2;
		align-self: center;
		margin-right: 8px;
		padding: 0 6px;
		min-width: 38px;
		height: 16px;
		font-family: var(--font-mono);
		font-size: 9.5px;
		letter-spacing: 0.04em;
		text-transform: lowercase;
		text-align: center;
		color: var(--text-muted);
		background: transparent;
		border: 1px solid var(--border-soft);
		border-radius: 3px;
		cursor: pointer;
		opacity: 0;
		transition: opacity 80ms ease-out, background 80ms ease-out, color 80ms ease-out, border-color 80ms ease-out;
	}
	.row:hover .cmp,
	.row:focus-within .cmp { opacity: 1; }
	.cmp:hover { color: var(--text-primary); border-color: var(--border-element); }
	.cmp:focus-visible { opacity: 1; outline: 1px solid var(--accent); outline-offset: 1px; }
	.cmp:disabled { cursor: not-allowed; opacity: 0; }
	.cmp.cmp-from,
	.cmp.cmp-to,
	.cmp.cmp-base-only { opacity: 1; color: var(--text-primary); }
	.cmp.cmp-base-only {
		background: var(--surface-3);
		border-color: var(--border-element);
		color: var(--text-primary);
	}
	.cmp.cmp-from {
		background: var(--status-error);
		border-color: var(--status-error);
		color: var(--surface-0);
	}
	.cmp.cmp-to {
		background: var(--status-ok);
		border-color: var(--status-ok);
		color: var(--surface-0);
	}

	.empty-row {
		padding: 8px 12px;
		color: var(--text-muted);
		font-family: var(--font-mono);
		font-size: 11px;
	}
</style>
