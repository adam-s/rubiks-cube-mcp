<script lang="ts">
	// Right pane of the full-page prompts view. Three internal tabs:
	//   Body — read by default, "Edit" toggles a textarea editor.
	//   Runs — every run in `recentRuns` whose meta.prompt_version_id matches.
	//   Diff — only enabled when two versions are picked in VersionList.
	//
	// Tab state lives in `ui.vdTab` so the player-piano channel can drive
	// it. Local effects (compare-pair → "diff", openEditor → "body")
	// keep working — they just write `ui.vdTab` instead of a local rune.

	import type { Prompt, RecentRun } from "$lib/api";
	import { Button } from "$lib/components/ui/button";
	import DiffView from "$lib/components/prompts/DiffView.svelte";
	import PaneHeader from "$lib/components/prompts/PaneHeader.svelte";
	import { promptStore } from "$lib/assets/PromptStore";
	import { ui } from "$lib/stores/ui.svelte";
	import { timeago } from "$lib/format";
	import { runsForPrompt } from "$lib/derive/promptStats";
	import { cn } from "$lib/utils";

	interface Props {
		prompt: Prompt | null;
		recentRuns: RecentRun[];
		// External signal: parent flips this true to open the editor on
		// the body tab (e.g. when user clicks "+ new version" in the
		// VersionList footer). Bindable so we can flip it back to false
		// once we've handled it.
		openEditor: boolean;
	}
	let { prompt, recentRuns, openEditor = $bindable() }: Props = $props();

	let editing = $state(false);
	let draftBody = $state("");
	let saving = $state(false);
	let error = $state<string | null>(null);
	let toast = $state<string | null>(null);
	let toastTimer: ReturnType<typeof setTimeout> | null = null;

	const versions = $derived(prompt ? [...prompt.versions].sort((a, b) => b.version - a.version) : []);
	const selected = $derived(
		versions.find((v) => v.id === ui.activePromptVersionId) ?? versions[0] ?? null,
	);
	const isHead = $derived(!!prompt && selected !== null && selected.id === prompt.head_version_id);
	const bodyStats = $derived.by(() => {
		if (!selected) return null;
		const text = selected.body ?? "";
		const lines = text.length === 0 ? 0 : text.split(/\r\n|\r|\n/).length;
		return { chars: text.length, lines };
	});

	// Diff selection — both ends resolved against the current prompt's
	// versions so a stale id from another prompt is a no-op.
	const compare = $derived.by(() => {
		const [aId, bId] = ui.promptsCompareIds;
		const a = aId ? versions.find((v) => v.id === aId) ?? null : null;
		const b = bId ? versions.find((v) => v.id === bId) ?? null : null;
		return { a, b, ready: a !== null && b !== null };
	});

	// Parent says "open the editor" → switch to Body tab + enter edit
	// mode + seed the textarea with the selected version's body.
	$effect(() => {
		if (!openEditor) return;
		ui.vdTab = "body";
		if (selected) draftBody = selected.body;
		editing = true;
		openEditor = false;
	});

	// When the active version changes, reset the editor (a stale draft
	// from a different version is confusing) and exit edit mode. Skip
	// the first run — we mustn't trample edit mode the openEditor effect
	// just turned on for the freshly-mounted component.
	let lastSelectedId: string | null = null;
	$effect(() => {
		const id = selected?.id ?? null;
		if (lastSelectedId === null) { lastSelectedId = id; return; }
		if (id === lastSelectedId) return;
		lastSelectedId = id;
		editing = false;
		error = null;
	});

	// Diff tab is selection-driven, but only on the *transition*: when
	// the pair becomes ready, open diff; when it drops below two while
	// diff is showing, revert to body. We deliberately do NOT re-force
	// diff every render — otherwise a manual switch to Body or Runs
	// (whether user-clicked or driven via set_vd_tab) bounces back to
	// diff because the effect would re-fire on the vdTab write.
	let lastCompareReady = $state(false);
	$effect(() => {
		const ready = compare.ready;
		if (ready && !lastCompareReady) {
			ui.vdTab = "diff";
		} else if (!ready && ui.vdTab === "diff") {
			ui.vdTab = "body";
		}
		lastCompareReady = ready;
	});

	function startEdit() {
		if (!selected) return;
		draftBody = selected.body;
		editing = true;
		error = null;
	}
	function cancelEdit() {
		editing = false;
		draftBody = "";
		error = null;
	}
	async function saveEdit() {
		if (!prompt || !selected) return;
		const next = draftBody;
		const cur = selected.body;
		if (next === cur) { editing = false; return; }
		saving = true;
		error = null;
		try {
			const ws = ui.selectedWorkspaceId ?? "default";
			const updated = await promptStore.put({
				workspace: ws,
				prompt: { id: prompt.id, name: prompt.name, body: next, variables: selected.variables },
			});
			editing = false;
			// Pin the active version to the new head so the user stays
			// looking at what they just saved (otherwise the list reorders
			// under them and they lose orientation).
			ui.activePromptVersionId = updated.head_version_id;
			ui.bumpReload();
			showToast(`v${updated.versions.length} created`);
		} catch (e) {
			error = (e as Error).message;
		} finally {
			saving = false;
		}
	}

	function showToast(msg: string) {
		toast = msg;
		if (toastTimer) clearTimeout(toastTimer);
		toastTimer = setTimeout(() => (toast = null), 2400);
	}

	function jumpToRun(r: RecentRun) {
		ui.focused = {
			kind: "run",
			id: r.run_id,
			session_id: r.session_id,
			workspace: r.workspace,
		};
		ui.viewMode = "timeline";
	}

	const versionRuns = $derived.by(() => {
		if (!prompt || !selected) return [];
		return runsForPrompt(recentRuns, prompt.id).filter(
			(r) => typeof r.meta?.prompt_version_id === "string" && r.meta.prompt_version_id === selected.id,
		);
	});

	function launchRunFromVersion() {
		if (!prompt || !selected) return;
		ui.openWizard({
			promptId: prompt.id,
			promptVersionId: selected.id,
			// Don't carry the active agent — picking a fresh agent is a
			// common reason a user clicks "+ new run" from a version.
			agentId: null,
			startAt: "agent",
		});
	}

	const headerCrumbs = $derived.by(() => {
		if (!prompt) return ["no prompt", "no version"];
		if (!selected) return [prompt.name, "no version"];
		return [prompt.name, `v${selected.version}${isHead ? " (head)" : ""}`];
	});
</script>

<div class="vd" data-testid="version-detail">
	<PaneHeader
		crumbs={headerCrumbs}
		actionLabel={selected ? "+ new run" : undefined}
		onAction={selected ? launchRunFromVersion : undefined}
		testid="vd-header"
		actionTestid="vd-new-run"
	/>

	<div class="vd-tabs" role="tablist" aria-label="Version detail">
		<button
			type="button"
			role="tab"
			class={cn("vd-tab", ui.vdTab === "body" && "on")}
			aria-selected={ui.vdTab === "body"}
			data-testid="vd-tab-body"
			onclick={() => (ui.vdTab = "body")}
		>Body</button>
		<button
			type="button"
			role="tab"
			class={cn("vd-tab", ui.vdTab === "runs" && "on")}
			aria-selected={ui.vdTab === "runs"}
			data-testid="vd-tab-runs"
			onclick={() => (ui.vdTab = "runs")}
		>Runs <span class="vd-tab-count">({versionRuns.length})</span></button>
		<!-- Diff tab is read-only: it lights up automatically when two
		     versions are selected in the list (compare.ready) and reverts
		     to Body otherwise. No onclick — selection drives the tab. -->
		<span
			role="tab"
			class={cn("vd-tab", "vd-tab-static", ui.vdTab === "diff" && "on", !compare.ready && "off")}
			aria-selected={ui.vdTab === "diff"}
			aria-disabled={!compare.ready}
			data-testid="vd-tab-diff"
		>Diff</span>
	</div>

	<div class="vd-body">
		{#if ui.vdTab === "body"}
			{#if !prompt}
				<p class="empty">Pick a prompt to see its body.</p>
			{:else if !selected}
				<p class="empty">No version selected.</p>
			{:else if editing}
				<div class="editor">
					<textarea
						bind:value={draftBody}
						rows="14"
						class="ed-area"
						data-testid="vd-editor-textarea"
						aria-label="Prompt body"
					></textarea>
					{#if error}<p class="error">{error}</p>{/if}
					<div class="ed-foot">
						<Button size="sm" variant="outline" onclick={cancelEdit} disabled={saving}>Cancel</Button>
						<Button size="sm" onclick={saveEdit} disabled={saving} data-testid="vd-editor-save">
							{saving ? "Saving…" : "Save"}
						</Button>
					</div>
				</div>
			{:else}
				<div class="body-wrap">
					<div class="body-meta" data-testid="vd-body-meta">
						<span>v{selected.version}</span>
						<span>{isHead ? "head" : "pinned"}</span>
						{#if bodyStats}
							<span>{bodyStats.lines} lines</span>
							<span>{bodyStats.chars} chars</span>
						{/if}
					</div>
					<pre class="body" data-testid="vd-body">{selected.body}</pre>
					<div class="body-actions">
						<Button size="sm" variant="outline" onclick={startEdit} data-testid="vd-edit">Edit</Button>
					</div>
				</div>
			{/if}
		{:else if ui.vdTab === "runs"}
			{#if !prompt}
				<p class="empty">Pick a prompt to see runs.</p>
			{:else if !selected}
				<p class="empty">No version selected.</p>
			{:else if versionRuns.length === 0}
				<p class="empty">No runs used this version yet.</p>
			{:else}
				<ul class="runs" data-testid="vd-runs">
					{#each versionRuns as r (r.run_id)}
						{@const m = r.meta ?? {}}
						<li>
							<button
								type="button"
								class={cn("run-row", r.status === "solved" && "solved", r.status === "failed" && "failed")}
								onclick={() => jumpToRun(r)}
								data-testid="vd-run-row"
								data-run-id={r.run_id}
							>
								<span class="run-status">{r.status}</span>
								<span class="run-id truncate">{r.run_id}</span>
								<span class="run-meta">
									{typeof m.model === "string" ? m.model : (typeof m.provider === "string" ? m.provider : "—")}
								</span>
								<span class="run-time">{r.started_ns ? timeago(r.started_ns) : ""}</span>
							</button>
						</li>
					{/each}
				</ul>
			{/if}
		{:else if ui.vdTab === "diff"}
			{#if compare.ready && compare.a && compare.b}
				<div class="diff-head">
					<span class="diff-side">v{compare.a.version}</span>
					<span class="diff-arrow">→</span>
					<span class="diff-side">v{compare.b.version}</span>
				</div>
				<DiffView left={compare.a.body} right={compare.b.body} maxHeightClass="max-h-[60vh]" data-testid="vd-diff" />
			{:else}
				<p class="empty">Select two versions in the list to compare.</p>
			{/if}
		{/if}
	</div>

	{#if toast}
		<div class="toast" role="status" data-testid="vd-toast">{toast}</div>
	{/if}
</div>

<style>
	.vd {
		flex: 1 1 auto;
		min-width: 0;
		display: flex;
		flex-direction: column;
		overflow: hidden;
		font-size: 11.5px;
		position: relative;
	}
	.vd-tabs {
		flex: 0 0 auto;
		display: flex;
		gap: 0;
		border-bottom: 1px solid var(--border-soft);
		background: var(--surface-2);
	}
	.vd-tab {
		background: transparent;
		border: 0;
		border-bottom: 2px solid transparent;
		padding: 6px 14px;
		font-family: var(--font-mono);
		font-size: 11px;
		color: var(--text-muted);
		cursor: pointer;
		text-transform: lowercase;
	}
	.vd-tab:hover:not([disabled]):not(.vd-tab-static) { color: var(--text-secondary); }
	.vd-tab.on { color: var(--text-primary); border-bottom-color: var(--accent); }
	.vd-tab[disabled], .vd-tab[aria-disabled="true"] { color: var(--text-muted); opacity: 0.5; cursor: not-allowed; }
	.vd-tab-static { cursor: default; user-select: none; }
	.vd-tab-static.off { opacity: 0.5; }
	.vd-tab-count { color: var(--text-muted); margin-left: 2px; }

	.vd-body {
		flex: 1 1 auto;
		min-height: 0;
		overflow-y: auto;
		padding: 12px 16px;
	}
	.empty {
		padding: 24px 0;
		color: var(--text-muted);
		font-size: 12px;
	}
	.body-wrap { display: flex; flex-direction: column; gap: 8px; }
	.body-meta {
		display: flex;
		align-items: center;
		gap: 8px;
		min-height: var(--row-compact);
		color: var(--text-muted);
		font-family: var(--font-mono);
		font-size: 10.5px;
		border-bottom: 1px solid var(--border-soft);
	}
	.body-meta span:first-child { color: var(--text-secondary); }
	.body-actions { display: flex; justify-content: flex-end; }
	.body {
		border: 1px solid var(--border-soft);
		background: var(--surface-1);
		border-radius: 4px;
		padding: 10px 12px;
		font-family: "JetBrains Mono", ui-monospace, monospace;
		font-size: 11px;
		line-height: 1.5;
		max-height: 60vh;
		overflow: auto;
		white-space: pre-wrap;
		margin: 0;
	}
	.editor { display: flex; flex-direction: column; gap: 8px; }
	.ed-area {
		min-height: 220px;
		border: 1px solid var(--border-element);
		background: var(--surface-1);
		border-radius: 4px;
		padding: 8px 10px;
		font-family: "JetBrains Mono", ui-monospace, monospace;
		font-size: 11px;
		line-height: 1.5;
		color: var(--text-primary);
		resize: vertical;
	}
	.ed-area:focus-visible { outline: 1px solid var(--accent); outline-offset: -1px; }
	.ed-foot { display: flex; justify-content: flex-end; gap: 6px; }
	.error { color: var(--status-error); font-size: 11px; margin: 0; }

	.runs {
		list-style: none;
		margin: 0;
		padding: 0;
		display: flex;
		flex-direction: column;
		gap: 1px;
	}
	.run-row {
		display: grid;
		grid-template-columns: 80px 1fr auto auto;
		align-items: center;
		gap: 8px;
		width: 100%;
		padding: 5px 8px;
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
	.truncate { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }

	.diff-head {
		display: flex;
		align-items: center;
		gap: 6px;
		font-family: var(--font-mono);
		font-size: 11px;
		color: var(--text-muted);
		margin-bottom: 6px;
	}
	.diff-arrow { color: var(--text-muted); }
	.diff-side { color: var(--text-primary); font-weight: 500; }

	.toast {
		position: absolute;
		right: 14px;
		bottom: 14px;
		background: var(--surface-3);
		color: var(--text-primary);
		border: 1px solid var(--border-element);
		border-radius: 4px;
		padding: 6px 10px;
		font-family: var(--font-mono);
		font-size: 11px;
		box-shadow: 0 4px 18px rgba(0, 0, 0, 0.18);
	}
</style>
