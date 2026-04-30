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
	import { TabStrip } from "$lib/components/ui/tab-strip";
	import DiffView from "$lib/components/prompts/DiffView.svelte";
	import IterationsTab from "$lib/components/prompts/IterationsTab.svelte";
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
	// Body stats follow the editor when in edit mode, so the user gets
	// a live char/line counter as they type. View mode reads the saved
	// body. Either way, the header strip stays mounted in the same spot.
	const bodyStats = $derived.by(() => {
		if (!selected) return null;
		const text = editing ? draftBody : (selected.body ?? "");
		const lines = text.length === 0 ? 0 : text.split(/\r\n|\r|\n/).length;
		return { chars: text.length, lines };
	});

	// Diff is live whenever a base is armed AND it points to a different
	// version than the one being viewed. The "to" side of the diff is
	// always the active version, which means clicking a different row's
	// body in VersionList automatically updates one side of the diff
	// (the bug we used to hit when the pair was a frozen [a, b] tuple).
	// Direction is chronological so the arrow always reads forward in time.
	const compare = $derived.by(() => {
		const baseId = ui.compareBaseId;
		const activeId = selected?.id ?? null;
		const x = baseId ? versions.find((v) => v.id === baseId) ?? null : null;
		const y = activeId ? versions.find((v) => v.id === activeId) ?? null : null;
		if (!x || !y || x.id === y.id) return { a: x, b: y, ready: false };
		const [a, b] = x.version <= y.version ? [x, y] : [y, x];
		return { a, b, ready: true };
	});

	function exitCompare() {
		ui.compareBaseId = null;
		ui.vdTab = "body";
	}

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

	// Tab transitions are driven explicitly by user gestures (the diff
	// button arms the base AND switches to the diff tab; "× clear" exits
	// diff AND reverts to body). The one automatic case left is the
	// degenerate "base became equal to active" — typically because the
	// user clicked the body of the very row they had armed. The diff
	// would be empty in that state, so bounce to Body. We deliberately
	// keep `compareBaseId` armed: if the user navigates active back to a
	// different row, the diff is meaningful again and they can click
	// the (still-enabled) Diff tab to see it.
	let prevReady = $state(false);
	$effect(() => {
		const ready = compare.ready;
		if (!ready && prevReady && ui.vdTab === "diff") {
			ui.vdTab = "body";
		}
		prevReady = ready;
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
		// prompt.name is already shown in col 1's selection — repeating
		// it here adds a third copy across the row. Show only the
		// version-specific tail.
		if (!prompt) return ["version"];
		if (!selected) return ["no version"];
		return [`v${selected.version}${isHead ? " (head)" : ""}`];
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

	<TabStrip
		ariaLabel="Version detail"
		activeId={ui.vdTab}
		onSelect={(id) => (ui.vdTab = id as "body" | "runs" | "diff" | "iterations")}
		tabs={[
			{ id: "body", label: "Body", testid: "vd-tab-body" },
			{ id: "runs", label: "Runs", count: versionRuns.length, testid: "vd-tab-runs" },
			{ id: "diff", label: "Diff", disabled: !compare.ready, testid: "vd-tab-diff" },
			{ id: "iterations", label: "Iterations", testid: "vd-tab-iterations" },
		]}
	/>

	<div class="vd-body">
		{#if ui.vdTab === "body"}
			{#if !prompt}
				<p class="empty">Pick a prompt to see its body.</p>
			{:else if !selected}
				<p class="empty">No version selected.</p>
			{:else}
				<div class="body-wrap">
					<!-- Header strip is mounted in the same spot regardless of mode.
					     Only the right-side action cluster and the body element
					     below swap between view and edit — the version chip /
					     head pill / lines·chars stay anchored. -->
					<div class="body-meta" data-testid="vd-body-meta">
						<span class="bm-id">v{selected.version}</span>
						{#if isHead}
							<span class="bm-head">head</span>
						{:else}
							<span class="bm-tag">pinned</span>
						{/if}
						{#if bodyStats}
							<span class="bm-stat">{bodyStats.lines} lines</span>
							<span class="bm-sep">·</span>
							<span class="bm-stat">{bodyStats.chars} chars</span>
						{/if}
						<span class="bm-spacer"></span>
						{#if editing}
							<Button size="sm" variant="outline" onclick={cancelEdit} disabled={saving}>Cancel</Button>
							<Button size="sm" onclick={saveEdit} disabled={saving} data-testid="vd-editor-save">
								{saving ? "Saving…" : "Save"}
							</Button>
						{:else}
							<Button size="sm" variant="outline" onclick={startEdit} data-testid="vd-edit">Edit</Button>
						{/if}
					</div>
					{#if editing}
						<textarea
							bind:value={draftBody}
							rows="14"
							class="ed-area"
							data-testid="vd-editor-textarea"
							aria-label="Prompt body"
						></textarea>
						{#if error}<p class="error">{error}</p>{/if}
					{:else}
						<pre class="body" data-testid="vd-body">{selected.body}</pre>
					{/if}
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
					<span class="diff-side from">v{compare.a.version}</span>
					<span class="diff-arrow">→</span>
					<span class="diff-side to">v{compare.b.version}</span>
					<button
						type="button"
						class="diff-exit"
						onclick={exitCompare}
						data-testid="vd-diff-exit"
						title="Clear the diff selection"
					>× clear</button>
				</div>
				<DiffView left={compare.a.body} right={compare.b.body} maxHeightClass="max-h-[60vh]" data-testid="vd-diff" />
			{:else}
				<p class="empty">Pick two versions in the list (the small "diff" button) to compare.</p>
			{/if}
		{:else if ui.vdTab === "iterations"}
			<IterationsTab promptId={prompt?.id ?? null} {recentRuns} />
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
	.vd-body {
		flex: 1 1 auto;
		min-height: 0;
		overflow-y: auto;
		padding: 12px 16px;
	}
	.empty {
		padding: 16px 0;
		color: var(--text-muted);
		font-size: 12px;
	}
	.body-wrap { display: flex; flex-direction: column; gap: 0; }
	/* Header strip: padded the same on all four sides so the v3 chip
	   lines up vertically with the pre body's first line of text below.
	   Mono 11px matches every other strip in the app (HeaderBar / TabStrip);
	   stats use the same 10px scale as the row-body stats line so the two
	   visual rhythms feel like one. */
	.body-meta {
		display: flex;
		align-items: center;
		gap: 8px;
		min-height: var(--row-compact);
		padding: 4px 0;
		color: var(--text-muted);
		font-family: var(--font-mono);
		font-size: 11px;
		font-variant-numeric: tabular-nums slashed-zero;
		border-bottom: 1px solid var(--border-soft);
	}
	.bm-id { color: var(--text-primary); font-weight: 500; }
	.bm-head,
	.bm-tag {
		font-size: 9.5px;
		letter-spacing: 0.02em;
		color: var(--text-secondary);
		background: var(--surface-2);
		border: 1px solid var(--border-soft);
		border-radius: 3px;
		padding: 0 5px;
		line-height: 14px;
	}
	.bm-stat { color: var(--text-secondary); font-size: 10px; letter-spacing: 0.02em; }
	.bm-sep { color: var(--border-element); user-select: none; }
	.bm-spacer { flex: 1 1 auto; }
	.body {
		background: transparent;
		padding: 12px 0 6px;
		font-family: "JetBrains Mono", ui-monospace, monospace;
		font-size: 11px;
		line-height: 1.55;
		max-height: 60vh;
		overflow: auto;
		white-space: pre-wrap;
		margin: 0;
		color: var(--text-primary);
	}
	/* The textarea sits directly inside .body-wrap (no editor wrapper)
	   so it lands in the same vertical position as the <pre> body —
	   both start 12px below the header strip's underline, so toggling
	   edit/view doesn't cause a visual jump. */
	.ed-area {
		margin-top: 12px;
		margin-bottom: 6px;
		min-height: 220px;
		border: 1px solid var(--border-element);
		background: var(--surface-1);
		border-radius: 4px;
		padding: 8px 10px;
		font-family: "JetBrains Mono", ui-monospace, monospace;
		font-size: 11px;
		line-height: 1.55;
		color: var(--text-primary);
		resize: vertical;
	}
	.ed-area:focus-visible { outline: 1px solid var(--accent); outline-offset: -1px; }
	.error { color: var(--status-error); font-size: 11px; margin: 6px 0 0; }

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
	.diff-side { font-weight: 500; }
	.diff-side.from { color: var(--status-error); }
	.diff-side.to { color: var(--status-ok); }
	.diff-exit {
		margin-left: auto;
		background: transparent;
		border: 1px solid var(--border-soft);
		border-radius: 3px;
		color: var(--text-muted);
		font-family: var(--font-mono);
		font-size: 10px;
		padding: 1px 6px;
		cursor: pointer;
		transition: color 80ms ease-out, border-color 80ms ease-out;
	}
	.diff-exit:hover { color: var(--text-primary); border-color: var(--border-element); }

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
