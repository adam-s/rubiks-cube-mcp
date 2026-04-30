<script lang="ts">
	import type { Agent, PromptListItem } from "$lib/api";
	import { promptStore } from "$lib/assets/PromptStore";
	import { agentStore } from "$lib/assets/AgentStore";
	import { ui } from "$lib/stores/ui.svelte";
	import { ChevronDown, ChevronRight } from "lucide-svelte";
	import { cn } from "$lib/utils";
	import { log } from "$lib/debug";

	type BranchKey = "prompts" | "agents";
	type ExpandedMap = Record<BranchKey, boolean>;
	const LS_KEY = "rubiks-dash:tree.expanded";
	const DEFAULT_EXPANDED: ExpandedMap = { prompts: true, agents: true };

	function loadExpanded(): ExpandedMap {
		if (typeof localStorage === "undefined") return { ...DEFAULT_EXPANDED };
		try {
			const raw = localStorage.getItem(LS_KEY);
			if (!raw) return { ...DEFAULT_EXPANDED };
			const v = JSON.parse(raw) as Partial<ExpandedMap>;
			return {
				prompts: v.prompts ?? DEFAULT_EXPANDED.prompts,
				agents: v.agents ?? DEFAULT_EXPANDED.agents,
			};
		} catch {
			return { ...DEFAULT_EXPANDED };
		}
	}
	function saveExpanded(v: ExpandedMap) {
		try { localStorage.setItem(LS_KEY, JSON.stringify(v)); } catch { /* ignore */ }
	}

	let prompts = $state<PromptListItem[]>([]);
	let agents = $state<Agent[]>([]);
	let loadError = $state<string | null>(null);

	let expanded = $state<ExpandedMap>(loadExpanded());
	function toggleBranch(b: BranchKey) {
		expanded = { ...expanded, [b]: !expanded[b] };
		saveExpanded(expanded);
	}

	$effect(() => {
		const ws = ui.selectedWorkspaceId;
		// Refetch when any other surface (wizard, PromptInspector
		// delete, etc.) bumps the global reload signal. Earlier this
		// lived in a separate effect that called `refresh()` (which
		// mutated a local `loadVersion`), which made that effect track
		// its own write and self-loop, hammering the API with /prompts
		// + /agents on every tick. ui.reloadVersion is the right
		// global signal — read it here directly.
		const reload = ui.reloadVersion;
		if (!ws) {
			prompts = []; agents = [];
			return;
		}
		loadError = null;
		log("WorkspaceTree.fetch", "load top-level", () => ({ ws, reload }));
		promptStore
			.list({ workspace: ws })
			.then((p) => (prompts = p))
			.catch((e) => { loadError = `prompts: ${(e as Error).message}`; });
		agentStore
			.list({ workspace: ws })
			.then((a) => (agents = a))
			.catch((e) => { loadError = `agents: ${(e as Error).message}`; });
	});

	function focusPrompt(id: string) {
		ui.focused = { kind: "prompt", id };
		// The tree mixes target + coach prompts in one list, so resolve
		// the right hub side from the record's `roles`. A prompt can
		// legitimately carry both roles (a coach that's also been used
		// as a target); when ambiguous prefer "target" since that's
		// the dominant authoring surface. Only land on coach when the
		// record is exclusively a coach.
		const rec = prompts.find((p) => p.id === id);
		const roles = rec?.roles ?? [];
		const isCoachOnly = roles.includes("coach") && !roles.includes("target");
		ui.focusPromptOfKind(isCoachOnly ? "coach" : "target", id);
	}
	function focusAgent(id: string) {
		ui.focused = { kind: "agent", id };
		ui.activeAgentId = id;
	}

	function newPrompt() {
		// "+ New prompt" from the tree → wizard at step 1 with no active
		// context (creating a prompt fresh, not in service of a launch).
		ui.openWizard({ promptId: null, agentId: null, startAt: "prompt" });
	}
	function newAgent() {
		// "+ New agent" → wizard at step 2 IF an active prompt exists;
		// otherwise step 1 (the user needs a prompt first to attach the
		// agent to). The wizard's active-context routing handles both.
		ui.openWizard({ agentId: null, startAt: ui.activePromptId ? "agent" : "prompt" });
	}
</script>

<div class="dash-tree" data-testid="workspace-tree">
	{#if !ui.selectedWorkspaceId}
		<p class="empty workspace-empty">Pick a workspace.</p>
	{/if}
	{#if loadError}
		<p class="tree-error" data-testid="tree-error">{loadError}</p>
	{/if}

	<!-- Prompts branch -->
	<div class="branch">
		<button
			type="button"
			class="branch-head"
			onclick={() => toggleBranch("prompts")}
			aria-expanded={expanded.prompts}
			data-testid="tree-branch"
			data-branch="prompts"
		>
			<span class="chev" aria-hidden="true">{#if expanded.prompts}<ChevronDown size="12" />{:else}<ChevronRight size="12" />{/if}</span>
			<span class="branch-label">Prompts</span>
			<span class="branch-count">{prompts.length}</span>
		</button>
		{#if expanded.prompts}
			<div class="branch-body">
				{#if prompts.length === 0}
					<p class="empty">No prompts yet.</p>
				{:else}
					<ul data-testid="prompt-list">
						{#each prompts as p (p.id)}
							<li>
								<button
									type="button"
									class={cn("tree-leaf", ui.activePromptId === p.id && "active")}
									onclick={() => focusPrompt(p.id)}
									data-testid="prompt-row"
									title={p.id}
								>
									<span class="rail" aria-hidden="true"></span>
									<span class="leaf-name truncate">{p.name}</span>
									<span class="leaf-meta">v{p.version}</span>
								</button>
							</li>
						{/each}
					</ul>
				{/if}
				<div class="branch-action">
					<button
						type="button"
						class="branch-add"
						onclick={newPrompt}
						data-testid="new-prompt-btn"
					>+ New prompt</button>
				</div>
			</div>
		{/if}
	</div>

	<!-- Agents branch -->
	<div class="branch">
		<button
			type="button"
			class="branch-head"
			onclick={() => toggleBranch("agents")}
			aria-expanded={expanded.agents}
			data-testid="tree-branch"
			data-branch="agents"
		>
			<span class="chev" aria-hidden="true">{#if expanded.agents}<ChevronDown size="12" />{:else}<ChevronRight size="12" />{/if}</span>
			<span class="branch-label">Agents</span>
			<span class="branch-count">{agents.length}</span>
		</button>
		{#if expanded.agents}
			<div class="branch-body">
				{#if agents.length === 0}
					<p class="empty">No agents yet.</p>
				{:else}
					<ul data-testid="agent-list">
						{#each agents as a (a.id)}
							<li>
								<button
									type="button"
									class={cn("tree-leaf", ui.activeAgentId === a.id && "active")}
									onclick={() => focusAgent(a.id)}
									data-testid="agent-row"
									title={a.id}
								>
									<span class="rail" aria-hidden="true"></span>
									<span class="leaf-name truncate">{a.name}{#if a.kind !== "solver"} · {a.kind}{/if}</span>
									<span class="leaf-meta truncate">{a.provider}{a.model ? "/" + a.model : ""}</span>
								</button>
							</li>
						{/each}
					</ul>
				{/if}
				<div class="branch-action">
					<button
						type="button"
						class="branch-add"
						onclick={newAgent}
						data-testid="new-agent-btn"
					>+ New agent</button>
				</div>
			</div>
		{/if}
	</div>
</div>

<style>
	.dash-tree {
		flex: 1 1 auto;
		overflow-y: auto;
		padding: 4px 0 8px 0;
		display: flex;
		flex-direction: column;
	}
	.tree-error {
		padding: 6px 10px;
		font-size: 11px;
		color: var(--status-error);
	}
	.branch { display: flex; flex-direction: column; }
	.branch-head {
		display: grid;
		grid-template-columns: 12px minmax(0, 1fr) auto;
		align-items: center;
		gap: 6px;
		width: 100%;
		height: var(--row-default);
		padding: 0 10px;
		background: transparent;
		border: 0;
		text-align: left;
		cursor: pointer;
		color: var(--text-secondary);
		font-family: var(--font-sans);
		font-size: 11px;
		font-weight: 600;
		text-transform: uppercase;
		letter-spacing: 0.04em;
		transition: background var(--motion-snap, 80ms) ease-out;
	}
	.branch-head:hover { background: var(--surface-3); }
	.chev {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		width: 12px;
		height: 12px;
		color: var(--text-muted);
		flex-shrink: 0;
	}
	.branch-label { color: var(--text-secondary); }
	.branch-count {
		font-family: var(--font-mono);
		font-size: 10px;
		color: var(--text-muted);
		font-weight: 500;
		letter-spacing: 0;
	}
	.branch-body { display: flex; flex-direction: column; }
	.branch-body :global(ul) {
		list-style: none;
		margin: 0;
		padding: 0;
		display: flex;
		flex-direction: column;
		gap: 0;
	}
	.branch-action { padding: 4px 10px 6px 22px; }
	/* Sidebar-local action button — mirrors the inspector's `.act` density
	   without pulling in the shadcn Button primitive. Subtle by default;
	   gains surface fill on hover so it reads as actionable inline. */
	.branch-add {
		display: inline-flex;
		align-items: center;
		height: 18px;
		padding: 0 6px;
		background: transparent;
		border: 1px solid var(--border-soft);
		border-radius: var(--radius-sm);
		color: var(--text-muted);
		font-family: var(--font-mono);
		font-size: 10px;
		letter-spacing: 0.02em;
		cursor: pointer;
		transition: background var(--motion-snap, 80ms) var(--ease-out, ease-out),
			color var(--motion-snap, 80ms) var(--ease-out, ease-out),
			border-color var(--motion-snap, 80ms) var(--ease-out, ease-out);
	}
	.branch-add:hover {
		background: var(--surface-3);
		color: var(--text-primary);
		border-color: var(--border-element);
	}
	.branch-add:focus-visible {
		outline: 1px solid var(--accent);
		outline-offset: 1px;
	}
	.empty {
		padding: 4px 10px 4px 22px;
		color: var(--text-muted);
		font-size: 11px;
	}
	.workspace-empty { padding: 8px 10px; }

	.tree-leaf {
		display: grid;
		grid-template-columns: 2px minmax(0, 1fr) auto;
		align-items: center;
		gap: 8px;
		width: 100%;
		height: var(--row-default);
		padding: 0 10px 0 16px;
		background: transparent;
		border: 0;
		text-align: left;
		cursor: pointer;
		color: var(--text-primary);
		font-family: var(--font-sans);
		font-size: 11px;
		transition: background var(--motion-snap, 80ms) ease-out;
	}
	.tree-leaf:hover { background: var(--surface-3); }
	.tree-leaf.active { background: var(--surface-3); }
	.tree-leaf .rail { width: 2px; height: 14px; background: transparent; border-radius: 1px; }
	.tree-leaf.active .rail { background: var(--accent); }
	.tree-leaf:focus-visible { outline: 1px solid var(--accent); outline-offset: -1px; }
	.leaf-name { font-weight: 500; }
	.leaf-meta {
		font-family: var(--font-mono);
		font-size: 10px;
		color: var(--text-muted);
		letter-spacing: 0.01em;
	}
	.truncate {
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
		min-width: 0;
	}
</style>
