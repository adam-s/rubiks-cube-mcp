<script lang="ts">
	import type { RunSummaryDetail } from "$lib/api";
	import { ApiError } from "$lib/api";
	import { runStore } from "$lib/assets/RunStore";
	import { ui } from "$lib/stores/ui.svelte";
	import { timeago } from "$lib/format";
	import { log } from "$lib/debug";
	import RunNotes from "./RunNotes.svelte";

	interface Props {
		run_id: string;
		workspace: string;
		session_id: string;
	}
	let { run_id, workspace, session_id }: Props = $props();

	let summary = $state<RunSummaryDetail | null>(null);
	let error = $state<string | null>(null);

	async function shouldRetryMissingRun(id: string, ws: string, s: string): Promise<boolean> {
		if (ui.activeRuns.has(id)) return true;
		try {
			const active = await runStore.active();
			return active.some((r) => r.run_id === id && r.workspace === ws && r.session_id === s);
		} catch {
			// If /active is unavailable, preserve the old conservative retry
			// behavior instead of clearing a just-launched run too eagerly.
			return true;
		}
	}

	$effect(() => {
		summary = null;
		error = null;
		const id = run_id;
		const ws = workspace;
		const s = session_id;
		let cancelled = false;
		// Retry the summary fetch on 404 before self-healing. A freshly-
		// launched run returns its id from POST /runs *before* the runner
		// has flushed run_start to JSONL — there's a ~30-500ms race window
		// where the summary endpoint legitimately 404s. Without retries,
		// the wizard's "set focus on launch" flow fires this branch
		// immediately, clearing focus and erasing the user's just-launched
		// run before they see it. Retry budget chosen to cover real-provider
		// startup latency without delaying actual stale-URL recovery: 4
		// attempts, ~100/200/400/800ms = 1.5s total worst case.
		const RETRY_DELAYS_MS = [100, 200, 400, 800];
		(async () => {
			for (let attempt = 0; ; attempt++) {
				try {
					const r = await runStore.summary(id, { workspace: ws, session: s });
					if (!cancelled) summary = r;
					return;
				} catch (e) {
					if (cancelled) return;
					if (e instanceof ApiError && e.status === 404) {
						if (!(await shouldRetryMissingRun(id, ws, s))) {
							log("RunInspector.summary", "404 -- clearing inactive stale focus", () => ({ id, ws, s }));
							ui.focused = null;
							return;
						}
						if (attempt < RETRY_DELAYS_MS.length) {
							log("RunInspector.summary", `404 -- retry in ${RETRY_DELAYS_MS[attempt]}ms`, () => ({ id, attempt }));
							await new Promise((r) => setTimeout(r, RETRY_DELAYS_MS[attempt]));
							if (cancelled) return;
							continue;
						}
						// All retries exhausted — this really is a stale focus.
						// 404 means this (workspace, session, run) tuple doesn't
						// exist on the backend. Typical causes: a stale URL
						// after workspace switch; the run was deleted. Clear
						// focus so the dashboard self-heals back to empty.
						log("RunInspector.summary", "404 -- clearing stale focus", () => ({ id, ws, s }));
						ui.focused = null;
						return;
					}
					error = (e as Error).message;
					return;
				}
			}
		})();
		return () => { cancelled = true; };
	});

	const live = $derived(ui.activeRuns.has(run_id));
	const cost = $derived(summary ? `$${summary.cost_usd.toFixed(4)}` : "—");

	let deleteArmed = $state(false);
	let deleteTimer: ReturnType<typeof setTimeout> | null = null;
	let deleteError = $state<string | null>(null);

	function disarmDelete() {
		deleteArmed = false;
		if (deleteTimer) { clearTimeout(deleteTimer); deleteTimer = null; }
	}

	async function onDelete() {
		if (!deleteArmed) {
			// First click: arm the action; auto-revert after 4 s so a stray click
			// doesn't sit primed forever.
			deleteArmed = true;
			deleteError = null;
			deleteTimer = setTimeout(disarmDelete, 4000);
			return;
		}
		disarmDelete();
		try {
			await runStore.delete(run_id, { workspace, session: session_id });
			ui.focused = null;
			ui.bumpReload();
		} catch (e) {
			deleteError = (e as Error).message;
		}
	}

	async function onCancel() {
		try { await runStore.cancel(run_id); } catch { /* ignore */ }
	}
	function onRerun() {
		ui.launchPrefill = {
			mode: "single",
			agent_id: summary?.agent_id ?? undefined,
			prompt_id: summary?.prompt_id ?? undefined,
			prompt_version_id: summary?.prompt_version_id ?? undefined,
		};
		ui.launchDialogOpen = true;
	}
	function onSweep() {
		ui.launchPrefill = {
			mode: "sweep",
			agent_id: summary?.agent_id ?? undefined,
			prompt_id: summary?.prompt_id ?? undefined,
			prompt_version_id: summary?.prompt_version_id ?? undefined,
		};
		ui.launchDialogOpen = true;
	}
	async function onCopyId() {
		try { await navigator.clipboard?.writeText?.(run_id); } catch { /* ignore */ }
	}
	function onOpenJsonl() {
		const url = `/api/workspaces/${encodeURIComponent(workspace)}/sessions/${encodeURIComponent(session_id)}/runs/${encodeURIComponent(run_id)}`;
		window.open(url, "_blank", "noopener");
	}
</script>

<div class="dash-ins" data-testid="run-inspector">
	{#if error}
		<p class="err">{error}</p>
	{:else if !summary}
		<p class="muted">Loading run…</p>
	{:else}
		<div class="head">
			<span class="lbl">RUN</span>
			<span class="status" data-status={live ? "live" : summary.status}>{(live ? "live" : summary.status).replace(/_/g, " ")}</span>
		</div>
		<div class="id">{run_id}</div>

		<!--
		  Grid trimmed to fields the sidebar row doesn't already
		  carry. Sidebar shows status, model (label), tokens (sum),
		  cost, turns, age — so the inspector keeps only what's
		  unique: provider, in/out token split, navigatable loop
		  chip. The redundant rows (turns, spent, started) collapse
		  into a single footer line below the actions.
		-->
		<dl class="grid">
			<dt>provider</dt><dd>{summary.provider ?? "—"}</dd>
			<dt>model</dt><dd>{summary.model ?? "—"}</dd>
			<dt>tok in/out</dt><dd>{summary.tokens_in}/{summary.tokens_out}</dd>
			{#if summary.loop_id}
				<dt>loop</dt>
				<dd>
					<button
						type="button"
						class="loop-link"
						onclick={() => {
							ui.viewMode = "prompts";
							if (summary?.workspace) ui.selectedWorkspaceId = summary.workspace;
							// A loop's prompt is always a target prompt (loops
							// evolve targets; coaches are the agent-side fixture).
							if (summary?.prompt_id) ui.focusPromptOfKind("target", summary.prompt_id);
						}}
						title="Open this loop's target prompt"
						data-testid="run-loop-link"
					>{summary.loop_id.slice(-8)} · iter {summary.iteration_index ?? "—"} · {summary.kind === "orchestrator" ? "orchestrator" : "solver"}</button>
				</dd>
			{/if}
		</dl>
		<!--
		  Footer line: a single dense row carrying the three fields
		  the sidebar already shows (turns / spent / age) so they're
		  reachable inside the inspector context without duplicating
		  the sidebar's grid. Reads as a sentence rather than a
		  table — different shape, same data.
		-->
		<div class="footer-line" data-testid="run-footer-line">
			{summary.turns} {summary.turns === 1 ? "turn" : "turns"} · {cost} ·
			{summary.started_ns ? timeago(summary.started_ns) : "—"}
		</div>

		<div class="actions" data-testid="run-actions">
			<div class="action-group primary" aria-label="Run launch actions">
				<button type="button" class="act" onclick={onRerun} data-testid="run-act-rerun">Re-run</button>
				<button type="button" class="act" onclick={onSweep} data-testid="run-act-sweep">Sweep…</button>
				{#if live}
					<button type="button" class="act danger" onclick={onCancel} data-testid="run-act-cancel">Cancel</button>
				{/if}
			</div>
			<div class="action-group utility" aria-label="Run utility actions">
				<button type="button" class="act" onclick={onCopyId} data-testid="run-act-copy">Copy run id</button>
				<button type="button" class="act" onclick={onOpenJsonl} data-testid="run-act-jsonl">Open JSONL</button>
			</div>
			<div class="action-group destructive" aria-label="Run destructive actions">
				<button
					type="button"
					class="act danger"
					onclick={onDelete}
					onblur={disarmDelete}
					data-testid="run-act-delete"
					data-armed={deleteArmed}
				>{deleteArmed ? "Click again to confirm" : "Delete run"}</button>
			</div>
			{#if deleteError}<span class="err" data-testid="run-delete-error">{deleteError}</span>{/if}
		</div>

		<RunNotes {run_id} {workspace} {session_id} />
	{/if}
</div>
