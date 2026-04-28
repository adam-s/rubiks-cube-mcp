<script lang="ts">
	import type { Prompt, RecentRun } from "$lib/api";
	import { promptStore } from "$lib/assets/PromptStore";
	import { Badge } from "$lib/components/ui/badge";
	import { Button } from "$lib/components/ui/button";
	import { ui } from "$lib/stores/ui.svelte";
	import { timeago } from "$lib/format";
	import { runsForPrompt, versionStats, formatStatsChip } from "$lib/derive/promptStats";
	import { cn } from "$lib/utils";
	import { ChevronDown, ChevronRight } from "lucide-svelte";
	// NewVersionDialog is the same dialog the right-rail PromptInspector
	// uses; lazy-import so it doesn't bloat the prompts-view first paint.
	// eslint-disable-next-line @typescript-eslint/no-explicit-any
	let NewVersionDialog = $state<any>(null);

	interface Props {
		prompt_id: string;
		workspace: string;
		recentRuns: RecentRun[];
	}
	let { prompt_id, workspace, recentRuns }: Props = $props();

	let prompt = $state<Prompt | null>(null);
	let error = $state<string | null>(null);
	let newVersionOpen = $state(false);
	// Older-versions are collapsed behind a single trigger row by default —
	// most users only care about head; the older ones are reference material.
	// Auto-opens if the user has selected a non-head version (so they can see
	// where they are in the list); they can collapse manually after.
	let olderExpanded = $state(false);

	$effect(() => {
		if (newVersionOpen && !NewVersionDialog) {
			import("$lib/components/library/NewVersionDialog.svelte").then((m) => (NewVersionDialog = m.default));
		}
	});

	$effect(() => {
		const id = prompt_id;
		const ws = workspace;
		// Track the global reload signal so PromptInspector's "+ new
		// version" / Delete (anything bumping `ui.reloadVersion`) causes
		// us to refetch — otherwise the center-pane detail goes stale
		// while the right-rail inspector reflects the change.
		void ui.reloadVersion;
		if (!id || !ws) {
			prompt = null;
			return;
		}
		let cancelled = false;
		promptStore.get(id, { workspace: ws })
			.then((p) => {
				if (cancelled) return;
				prompt = p;
				// Default the version pin to head when none is set, or when
				// the existing pin doesn't belong to this prompt.
				const cur = ui.activePromptVersionId;
				const validHere = cur && p.versions.some((v) => v.id === cur);
				if (!validHere) ui.activePromptVersionId = p.head_version_id;
			})
			.catch((e) => { if (!cancelled) error = (e as Error).message; });
		return () => { cancelled = true; };
	});

	const versions = $derived(prompt ? [...prompt.versions].sort((a, b) => b.version - a.version) : []);
	const selected = $derived(versions.find((v) => v.id === ui.activePromptVersionId) ?? versions[0] ?? null);
	const headVersion = $derived(versions.find((v) => v.id === prompt?.head_version_id) ?? null);
	const olderVersions = $derived(versions.filter((v) => v.id !== headVersion?.id));
	// Auto-expand if the active selection is a non-head version, so the user
	// sees the row they're focused on. Local state still wins after the user
	// explicitly toggles it (the effect only runs on prompt change).
	$effect(() => {
		if (selected && headVersion && selected.id !== headVersion.id) olderExpanded = true;
	});

	const promptRuns = $derived(prompt ? runsForPrompt(recentRuns, prompt.id) : []);
	const stats = $derived(versionStats(promptRuns));

	function pickVersion(vid: string) {
		ui.activePromptVersionId = vid;
	}

	function jumpToRun(r: RecentRun) {
		// Closes the prompt → run loop. selectedRunId setter routes focus
		// to the run; the timeline view picks it up on toggle.
		ui.focused = {
			kind: "run",
			id: r.run_id,
			session_id: r.session_id,
			workspace: r.workspace,
		};
		ui.viewMode = "timeline";
	}

	function newRunFromPrompt() {
		if (!prompt || !selected) return;
		ui.openWizard({
			promptId: prompt.id,
			promptVersionId: selected.id,
			// Don't carry the active agent — picking a fresh agent is a
			// common reason someone clicks this CTA. The wizard reads
			// activeAgentId on its own if the user wants to keep it.
			agentId: null,
		});
	}

	function newVersionFromPrompt() {
		if (!prompt || !selected) return;
		newVersionOpen = true;
	}
</script>

<div class="pd" data-testid="prompt-detail">
	{#if error}
		<p class="error">{error}</p>
	{:else if !prompt || !selected}
		<p class="empty">Pick a prompt on the left, or click "+ New" to create one.</p>
	{:else}
		<header class="head">
			<div class="title">
				<span class="name">{prompt.name}</span>
				<span class="sub">v{selected.version} of {versions.length} · {timeago(selected.created_ns)}</span>
			</div>
			<div class="cta">
				<Button size="sm" onclick={newRunFromPrompt} data-testid="new-run-from-prompt">
					+ New run<span class="run-cta-suffix"> from this prompt</span>
				</Button>
			</div>
		</header>

		<div class="grid">
			<div class="col">
				<div class="section-bar">
					<span class="section-label">Versions</span>
					<button
						type="button"
						class="bar-action"
						onclick={newVersionFromPrompt}
						data-testid="new-version-from-prompt"
					>+ new version</button>
				</div>
				<ul class="versions" data-testid="prompt-detail-versions">
					{#if headVersion}
						{@const chip = formatStatsChip(stats.get(headVersion.id) ?? { n: 0, solved: 0, cost: 0, costN: 0 })}
						<li>
							<button
								type="button"
								class={cn("v-row", headVersion.id === selected.id && "on")}
								onclick={() => pickVersion(headVersion.id)}
								data-testid="prompt-detail-version-row"
								data-version-id={headVersion.id}
							>
								<span class="v-id">v{headVersion.version} (head)</span>
								<span class="v-chip">{chip ?? ""}</span>
								<span class="v-time">{timeago(headVersion.created_ns)}</span>
							</button>
						</li>
					{/if}
					{#if olderVersions.length > 0}
						<li>
							<button
								type="button"
								class="v-toggle"
								onclick={() => (olderExpanded = !olderExpanded)}
								aria-expanded={olderExpanded}
								data-testid="prompt-detail-older-toggle"
							>
								<span class="v-toggle-chev">
									{#if olderExpanded}<ChevronDown size="11" />{:else}<ChevronRight size="11" />{/if}
								</span>
								<span class="v-toggle-label">
									{olderExpanded ? "hide older" : `${olderVersions.length} older ${olderVersions.length === 1 ? "version" : "versions"}`}
								</span>
							</button>
						</li>
						{#if olderExpanded}
							{#each olderVersions as v (v.id)}
								{@const chip = formatStatsChip(stats.get(v.id) ?? { n: 0, solved: 0, cost: 0, costN: 0 })}
								<li>
									<button
										type="button"
										class={cn("v-row v-row-older", v.id === selected.id && "on")}
										onclick={() => pickVersion(v.id)}
										data-testid="prompt-detail-version-row"
										data-version-id={v.id}
									>
										<span class="v-id">v{v.version}</span>
										<span class="v-chip">{chip ?? ""}</span>
										<span class="v-time">{timeago(v.created_ns)}</span>
									</button>
								</li>
							{/each}
						{/if}
					{/if}
				</ul>

				<div class="lbl">Body</div>
				<pre class="body">{selected.body}</pre>

				{#if selected.tags?.length}
					<div class="tags">
						{#each selected.tags as t (t)}<Badge variant="outline">{t}</Badge>{/each}
					</div>
				{/if}
			</div>

			<div class="col">
				<div class="section-bar">
					<span class="section-label">Runs that used this prompt ({promptRuns.length})</span>
				</div>
				<ul class="runs" data-testid="prompt-detail-runs">
					{#if promptRuns.length === 0}
						<li class="empty-row">No runs yet.</li>
					{/if}
					{#each promptRuns as r (r.run_id)}
						{@const m = r.meta ?? {}}
						{@const vid = typeof m.prompt_version_id === "string" ? m.prompt_version_id : null}
						{@const v = vid ? versions.find((vv) => vv.id === vid) : null}
						<li>
							<button
								type="button"
								class={cn("run-row", r.status === "solved" && "solved", r.status === "failed" && "failed")}
								onclick={() => jumpToRun(r)}
								data-testid="prompt-detail-run-row"
								data-run-id={r.run_id}
							>
								<span class="run-status">{r.status}</span>
								<span class="run-id truncate">{r.run_id}</span>
								<span class="run-meta">{v ? `v${v.version}` : "—"}</span>
								<span class="run-time">{r.started_ns ? timeago(r.started_ns) : ""}</span>
							</button>
						</li>
					{/each}
				</ul>
			</div>
		</div>
	{/if}
</div>

{#if prompt && selected && NewVersionDialog}
	<NewVersionDialog
		bind:open={newVersionOpen}
		setOpen={(v: boolean) => (newVersionOpen = v)}
		promptId={prompt.id}
		initialBody={selected.body}
	/>
{/if}

<style>
	.pd {
		flex: 1 1 auto;
		min-width: 0;
		display: flex;
		flex-direction: column;
		overflow: hidden;
		font-size: 11.5px;
		/* Container queries: lay this pane out by its own width, not the
		   viewport. The pane is squeezed between PromptList (left) and the
		   right Inspector, so its width can drop below 600px even on a
		   wide window. */
		container-type: inline-size;
		container-name: pd;
	}
	.empty, .error {
		padding: 24px;
		color: var(--text-muted);
		font-size: 12px;
	}
	.error { color: var(--status-error); }
	.head {
		display: flex;
		flex-wrap: wrap;            /* allow CTAs to wrap below title when narrow */
		align-items: center;
		justify-content: space-between;
		gap: 8px 12px;              /* row-gap, column-gap */
		padding: 10px 16px;
		border-bottom: 1px solid var(--border-soft);
		background: var(--surface-2);
		flex: 0 0 auto;
	}
	.title {
		display: flex;
		flex-direction: column;
		gap: 1px;
		min-width: 0;
		flex: 1 1 220px;            /* shrinkable but doesn't go below 220 unless wrapped */
	}
	/* Hyphenated names like "smoke-launch-retry" auto-break at hyphens by
	   default. Force single-line + ellipsis so the title doesn't stack
	   vertically when the pane is narrow. */
	.name {
		font-weight: 600;
		font-size: 13px;
		color: var(--text-primary);
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
		word-break: keep-all;
	}
	.sub { color: var(--text-muted); font-size: 11px; white-space: nowrap; }
	.cta { flex: 0 0 auto; display: flex; gap: 6px; align-items: center; }
	/* The "from this prompt" suffix is contextually redundant when the
	   pane is narrow (the prompt name is right there in the title). Hide
	   it below 540px (container width) to keep the run button compact. */
	.run-cta-suffix { display: none; }
	@container pd (min-width: 540px) {
		.run-cta-suffix { display: inline; }
	}
	.grid {
		flex: 1 1 auto;
		min-height: 0;
		display: grid;
		grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
		gap: 0;
		overflow: hidden;
	}
	/* When the pane is too narrow for two columns to be readable, stack
	   them vertically. The breakpoint is intentionally generous — both
	   labels are uppercase letterspaced, so they need room. */
	@container pd (max-width: 600px) {
		.grid {
			grid-template-columns: minmax(0, 1fr);
			grid-auto-rows: minmax(0, auto);
			overflow-y: auto;
		}
		.grid .col + .col {
			border-left: 0;
			border-top: 1px solid var(--border-soft);
		}
		.col { overflow-y: visible; }
	}
	.grid .col + .col { border-left: 1px solid var(--border-soft); }
	.col {
		display: flex;
		flex-direction: column;
		gap: 6px;
		padding: 0 16px 10px;
		overflow-y: auto;
		min-width: 0;
	}
	/* Mirrors PromptsView's `.viewport-bar` pattern — full-width section
	   header with a quiet inline action on the right, separated from the
	   list below by a hairline. Edge-to-edge on the column so the rule
	   reads as the same primitive as the prompts-view header. */
	.section-bar {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 8px;
		margin: 0 -16px;
		padding: 6px 16px;
		border-bottom: 1px solid var(--border-soft);
		font-family: var(--font-mono);
		font-size: 11px;
		color: var(--text-muted);
		text-transform: uppercase;
		letter-spacing: 0.04em;
	}
	.section-bar + ul,
	.section-bar + .body {
		margin-top: 6px;
	}
	.section-label { color: var(--text-muted); }
	.bar-action {
		background: transparent;
		border: 0;
		padding: 0;
		color: var(--text-muted);
		font-family: var(--font-mono);
		font-size: 11px;
		text-transform: none;
		letter-spacing: 0;
		cursor: pointer;
	}
	.bar-action:hover { color: var(--text-primary); }
	.bar-action:focus-visible { outline: 1px solid var(--accent); outline-offset: 2px; }
	.lbl {
		color: var(--text-muted);
		text-transform: uppercase;
		letter-spacing: 0.04em;
		font-size: 10px;
		font-weight: 600;
		margin-top: 6px;
	}
	.lbl:first-child { margin-top: 0; }
	.versions, .runs {
		list-style: none;
		margin: 0;
		padding: 0;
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
		padding: 4px 8px;
		background: transparent;
		border: 0;
		text-align: left;
		cursor: pointer;
		color: var(--text-primary);
		font-size: 11px;
		border-radius: 4px;
	}
	.v-row:hover { background: var(--surface-3); }
	.v-row.on { background: var(--surface-3); }
	.v-row-older .v-id { color: var(--text-secondary); font-weight: 400; }
	.v-id { font-weight: 500; }
	.v-chip { color: var(--text-muted); font-size: 10px; }
	.v-time { color: var(--text-muted); font-size: 10px; }
	.v-toggle {
		display: inline-flex;
		align-items: center;
		gap: 4px;
		padding: 4px 8px;
		background: transparent;
		border: 0;
		text-align: left;
		cursor: pointer;
		color: var(--text-muted);
		font-family: var(--font-mono);
		font-size: 10.5px;
		border-radius: 4px;
		width: fit-content;
	}
	.v-toggle:hover { color: var(--text-secondary); background: var(--surface-3); }
	.v-toggle-chev {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		color: var(--text-muted);
	}
	.body {
		border: 1px solid var(--border-soft);
		background: var(--surface-1);
		border-radius: 4px;
		padding: 8px 10px;
		font-family: "JetBrains Mono", ui-monospace, monospace;
		font-size: 10.5px;
		max-height: 220px;
		overflow: auto;
		white-space: pre-wrap;
		margin: 0;
	}
	.link {
		background: transparent;
		border: 0;
		color: var(--accent);
		text-decoration: underline;
		text-align: left;
		padding: 2px 0;
		cursor: pointer;
		font-size: 11px;
	}
	.tags { display: flex; gap: 4px; flex-wrap: wrap; }
	.run-row {
		display: grid;
		grid-template-columns: 60px 1fr auto auto;
		align-items: center;
		gap: 8px;
		width: 100%;
		padding: 4px 8px;
		background: transparent;
		border: 0;
		text-align: left;
		cursor: pointer;
		color: var(--text-primary);
		font-size: 11px;
		border-radius: 4px;
	}
	.run-row:hover { background: var(--surface-3); }
	.run-status {
		font-family: var(--font-mono);
		font-size: 10px;
		color: var(--text-muted);
		text-transform: uppercase;
	}
	.run-row.solved .run-status { color: var(--status-ok, #4caf50); }
	.run-row.failed .run-status { color: var(--status-error, #c0392b); }
	.run-id { font-family: var(--font-mono); font-size: 10px; color: var(--text-muted); }
	.run-meta { font-family: var(--font-mono); font-size: 10px; color: var(--text-secondary); }
	.run-time { color: var(--text-muted); font-size: 10px; }
	.empty-row { padding: 6px 8px; color: var(--text-muted); font-size: 11px; }
	.truncate { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
</style>
