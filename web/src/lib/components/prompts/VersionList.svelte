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
	import { runsForPrompt, versionStats } from "$lib/derive/promptStats";
	import { cn } from "$lib/utils";
	import { Pill } from "$lib/components/ui/pill";
	import { SubHeaderBar } from "$lib/components/ui/sub-header-bar";

	function fmtPct(n: number, solved: number): string {
		if (n === 0) return "—";
		return `${Math.round((solved / n) * 100)}%`;
	}
	function fmtCost(usd: number, costN: number): string {
		if (costN === 0 || usd <= 0) return "—";
		if (usd < 0.01) return "<$0.01";
		return `$${usd.toFixed(2)}`;
	}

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
		crumbs={[prompt
			? `${versions.length} version${versions.length === 1 ? "" : "s"}`
			: "versions"]}
		actionLabel={prompt ? "+ new version" : undefined}
		onAction={onNewVersion}
		testid="version-list-header"
		actionTestid="version-list-new"
	/>

	<!-- Subheader strip: matches VersionDetail's HeaderBar+TabStrip rhythm
	     so the three prompts-view columns share one vertical cadence. When
	     a prompt is selected, the strip carries the "+ Evolve" action;
	     otherwise it renders empty as a visual placeholder. -->
	{#if prompt}
		<SubHeaderBar
			actionLabel="+ Evolve"
			onAction={evolveFromVersion}
			testid="version-list-subheader"
			actionTestid="version-list-evolve"
		/>
	{:else}
		<SubHeaderBar testid="version-list-subheader" />
	{/if}

	{#if !prompt}
		<ul data-testid="version-list-rows">
			<li class="empty-row">Pick a prompt to see versions.</li>
		</ul>
	{:else}
		<!-- Same canonical row vocabulary as the col-1 prompt lists
		     (.dash-list-* in app.css). Parent grid owns the column
		     tracks; the row internals reuse the same typography,
		     padding, gaps, and rail. The trailing `action` column
		     hosts the diff button — kind-specific to this list. -->
		<ul class="dash-list" data-testid="version-list-rows">
			{#each versions as v (v.id)}
				{@const isHead = v.id === prompt.head_version_id}
				{@const isActive = v.id === ui.activePromptVersionId}
				{@const role = compareRole(v.id)}
				{@const s = stats.get(v.id) ?? { n: 0, solved: 0, cost: 0, costN: 0 }}
				<li
					class="dash-list-row"
					class:is-active={isActive}
					data-testid="version-row"
					data-version-id={v.id}
					data-version-role={isHead ? "head" : "version"}
					data-active={isActive ? "true" : "false"}
					data-compare={role}
				>
					<button
						type="button"
						class="dash-list-row-body"
						onclick={() => view(v.id)}
						data-testid="version-row-view"
						aria-pressed={isActive}
					>
						<span class="dash-list-rail" aria-hidden="true"></span>
						<span class="dash-list-line-1">
							<span class="dash-list-identity">v{v.version}</span>
							{#if isHead}
								<Pill label="head" />
							{/if}
							{#if autoVersionIds.has(v.id)}
								<Pill label="auto" />
							{/if}
						</span>
						<span class="dash-list-line-2">
							<span class="dash-list-cell">{s.n} {s.n === 1 ? "run" : "runs"}</span>
							<span class="dash-list-cell tone-secondary">{fmtPct(s.n, s.solved)}</span>
							<span class="dash-list-cell">{fmtCost(s.cost, s.costN)}</span>
							<span class="dash-list-time">{timeago(v.created_ns)}</span>
						</span>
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
	/* Diff button sits beside the clickable body at the row's right edge
	   (.dash-list-row is a flex row). Idle is invisible until the row is
	   hovered or focused; once toggled on it persists, colored by its
	   role. */
	.cmp {
		flex: 0 0 auto;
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
	.dash-list-row:hover .cmp,
	.dash-list-row:focus-within .cmp { opacity: 1; }
	.cmp:hover { color: var(--text-primary); border-color: var(--border-element); }
	.cmp:focus-visible { opacity: 1; outline: 1px solid var(--accent); outline-offset: 1px; }
	.cmp:disabled { cursor: not-allowed; opacity: 0; }
	/* Once armed, the chip stays visible — but as an outlined indicator
	   in role color, not a filled chip. The col-4 diff header (`v7 → v8`)
	   is the primary signal that a comparison is live; these chips just
	   mark which two rows the comparison points at. Filled red/green
	   competed with that primary signal three times over. */
	.cmp.cmp-from,
	.cmp.cmp-to,
	.cmp.cmp-base-only { opacity: 1; background: transparent; }
	.cmp.cmp-base-only {
		border-color: var(--border-element);
		color: var(--text-primary);
	}
	.cmp.cmp-from {
		border-color: var(--status-error);
		color: var(--status-error);
	}
	.cmp.cmp-to {
		border-color: var(--status-ok);
		color: var(--status-ok);
	}

	.empty-row {
		padding: 24px 12px;
		color: var(--text-muted);
		font-family: var(--font-mono);
		font-size: 11px;
	}

	/* Spread version number + chips across the full line-1 width */
	:global(.vl .dash-list-line-1) {
		justify-content: space-between;
	}
</style>
