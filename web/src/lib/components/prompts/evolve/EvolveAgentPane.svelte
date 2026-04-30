<script lang="ts">
	// Detail pane for the Coach OR Solver slot. Same shape for both —
	// TabStrip with three sub-views (Overview / Prompt / Config), an
	// embedded AgentPicker so the user can swap agents without leaving
	// the dialog, and a read-only render of the selected agent's facts,
	// linked prompt body, and default_config.
	//
	// Editing the agent itself (system prompt, JSON config) is a hand-
	// off to the Library — we surface the link, not the editor. Reason:
	// editing here would duplicate AgentFormDialog and turn the slot
	// pane into a multi-paragraph form. Photoshop's Layer Style does
	// the same — a few inline knobs, "Advanced" routes to its own
	// dialog.
	import type { Agent, Prompt, PromptListItem } from "$lib/api";
	import AgentPicker from "$lib/components/ui/agent-picker/AgentPicker.svelte";
	import EvolveSlotDetail from "./EvolveSlotDetail.svelte";
	import { ui } from "$lib/stores/ui.svelte";
	import { promptStore } from "$lib/assets/PromptStore";
	import { agentStore } from "$lib/assets/AgentStore";
	import { logErr } from "$lib/debug";
	import { humanizeApiError } from "$lib/api";
	import type { Tab } from "$lib/components/ui/tab-strip";

	// Mirror of `_ORCHESTRATOR_SYSTEM_PROMPT` from
	// packages/dashboard/src/dashboard/services/orchestrator.py:931. The
	// backend uses this same text when the orchestrator agent has no
	// linked prompt, so showing it here is honest about what's actually
	// running. If the backend default ever changes, sync this string —
	// the link in the comment above is the canonical source.
	const DEFAULT_COACH_SYSTEM_PROMPT = `You are a prompt-iteration coach. Your job
is to read the current head version of a target prompt, look at how the
previous iterations performed (cost, solved/not, score), and emit a
revised prompt body that is more likely to score well.

Output ONLY the new prompt body. No preamble, no commentary, no
markdown fences. The text you return becomes the next prompt version
verbatim. Do not echo the previous body unchanged.`;

	type Slot = "orchestrator" | "solver";
	type SubTab = "overview" | "prompt" | "config";

	interface Props {
		slot: Slot;
		value: string;
		agents: Agent[];
		prompts: PromptListItem[];     // workspace prompt index, used to resolve linked prompt name
		linkedPrompt: Prompt | null;    // fully-loaded linked prompt (if any) for body preview
		workspace: string;
		disabled: boolean;
		activeTab: SubTab;
		onTabSelect: (id: SubTab) => void;
		onSelect: (agent_id: string) => void;
		onCreated: (a: Agent) => void;
	}
	let {
		slot,
		value,
		agents,
		prompts,
		linkedPrompt,
		workspace,
		disabled,
		activeTab,
		onTabSelect,
		onSelect,
		onCreated,
	}: Props = $props();

	const slotLabel = $derived(slot === "orchestrator" ? "Coach" : "Solver");
	// testid prefix uses the slot semantic ("evolve-orchestrator", "evolve-solver")
	// rather than the display label so the e2e suite's selectors stay stable
	// even if we rename the user-facing label later.
	const testidPrefix = $derived(slot === "orchestrator" ? "evolve-orchestrator" : "evolve-solver");

	const selected = $derived(agents.find((a) => a.id === value) ?? null);
	const linkedListPrompt = $derived(
		selected?.prompt_id ? prompts.find((p) => p.id === selected.prompt_id) ?? null : null,
	);
	const configEntries = $derived(Object.entries(selected?.default_config ?? {}));

	const tabs: Tab[] = [
		{ id: "overview", label: "Overview", testid: `${testidPrefix}-tab-overview` },
		{ id: "prompt", label: "Prompt", testid: `${testidPrefix}-tab-prompt` },
		{ id: "config", label: "Config", testid: `${testidPrefix}-tab-config` },
	];

	function openAgentInLibrary() {
		if (!selected) return;
		ui.focused = { kind: "agent", id: selected.id };
		ui.sidebarTab = "library";
		ui.evolveDialogOpen = false;
	}

	function openLinkedPromptInPromptsView() {
		const id = linkedListPrompt?.id ?? selected?.prompt_id;
		if (!id) return;
		// An orchestrator agent's prompt_id is its coach prompt, so
		// land on the coach tab.
		ui.viewMode = "prompts";
		ui.focusPromptOfKind("coach", id);
		ui.evolveDialogOpen = false;
	}

	let customizing = $state(false);
	let customizeError = $state<string | null>(null);

	async function customizeCoachPrompt() {
		if (!selected || customizing) return;
		customizing = true;
		customizeError = null;
		try {
			// Mint a coach prompt seeded with the backend default, then
			// patch the orchestrator agent's prompt_id to point at it.
			// PromptStore.put with no `id` creates a new prompt; the
			// returned record carries the fresh id.
			const created = await promptStore.put({
				workspace,
				prompt: {
					name: `${selected.name} coach prompt`,
					body: DEFAULT_COACH_SYSTEM_PROMPT,
					variables: [],
				},
			});
			await agentStore.update(
				selected.id,
				{ prompt_id: created.id },
				{ workspace },
			);
			// Drop the user on PromptsView focused on the new prompt.
			// The minted record IS a coach prompt — land on the coach
			// tab so the hub's col-1 highlights the row instead of
			// silently losing it because the target list doesn't have
			// this id.
			ui.viewMode = "prompts";
			ui.focusPromptOfKind("coach", created.id);
			ui.evolveDialogOpen = false;
		} catch (e) {
			customizeError = humanizeApiError(e);
			logErr("EvolveAgentPane.customize", "failed", e);
		} finally {
			customizing = false;
		}
	}

	const crumbLabel = $derived(
		selected ? `${slotLabel} · ${selected.name}` : `${slotLabel} · pick one`,
	);
</script>

<EvolveSlotDetail
	crumbs={[crumbLabel]}
	{tabs}
	activeTabId={activeTab}
	onTabSelect={(id) => onTabSelect(id as SubTab)}
	testid={`${testidPrefix}-pane`}
>
	{#if activeTab === "overview"}
		<div class="overview">
			<label class="picker-row">
				<span class="picker-label">Switch {slotLabel.toLowerCase()}</span>
				<AgentPicker
					{slot}
					{value}
					{agents}
					{workspace}
					{disabled}
					testId={testidPrefix}
					{onSelect}
					{onCreated}
				/>
			</label>
			{#if selected}
				<dl class="facts">
					<dt>name</dt><dd>{selected.name}</dd>
					<dt>provider</dt><dd>{selected.provider}</dd>
					<dt>model</dt><dd>{selected.model ?? "—"}</dd>
					<dt>kind</dt><dd>{selected.kind}</dd>
					<dt>tool set</dt><dd>{selected.tool_set ?? "—"}</dd>
					<dt>linked prompt</dt>
					<dd>
						{#if linkedListPrompt}
							{linkedListPrompt.name} · v{linkedListPrompt.version}
						{:else if selected.prompt_id}
							<span class="muted">{selected.prompt_id}</span>
						{:else}
							<span class="muted">—</span>
						{/if}
					</dd>
				</dl>
				<div class="actions">
					<button
						type="button"
						class="link-action"
						onclick={openAgentInLibrary}
						data-testid={`${testidPrefix}-edit-in-library`}
					>edit in Library →</button>
				</div>
			{:else}
				<p class="empty">Pick a {slotLabel.toLowerCase()} above to see its details.</p>
			{/if}
		</div>
	{:else if activeTab === "prompt"}
		<div class="prompt-tab">
			{#if !selected}
				<p class="empty">Pick a {slotLabel.toLowerCase()} first.</p>
			{:else if linkedPrompt}
				<header class="prompt-meta">
					<span class="prompt-name">{linkedPrompt.name}</span>
					<button
						type="button"
						class="link-action"
						onclick={openLinkedPromptInPromptsView}
						data-testid={`${testidPrefix}-open-linked-prompt`}
					>open in PromptsView →</button>
				</header>
				<pre class="body" data-testid={`${testidPrefix}-prompt-body`}>{
					linkedPrompt.versions.find((v) => v.id === linkedPrompt.head_version_id)?.body
						?? linkedPrompt.versions[0]?.body
						?? ""
				}</pre>
			{:else if selected.prompt_id}
				<p class="empty">Linked prompt is loading…</p>
			{:else if slot === "orchestrator"}
				<!-- Backend wires agent.prompt_id → LLM call's system prompt
				     since commit b95a444. When unset, the call falls back
				     to this hardcoded text. Show it (read-only) so the user
				     knows what the coach is actually saying. The customize
				     button mints a new prompt seeded with this default and
				     links it, then drops the user in PromptsView to edit. -->
				<header class="prompt-meta">
					<span class="prompt-name muted">default coaching prompt</span>
					<button
						type="button"
						class="link-action"
						onclick={customizeCoachPrompt}
						disabled={customizing}
						data-testid={`${testidPrefix}-customize`}
					>{customizing ? "creating…" : "+ customize coach prompt"}</button>
				</header>
				<pre class="body" data-testid={`${testidPrefix}-default-coach-body`}>{DEFAULT_COACH_SYSTEM_PROMPT}</pre>
				{#if customizeError}
					<p class="form-err" data-testid={`${testidPrefix}-customize-error`}>{customizeError}</p>
				{:else}
					<p class="footnote">
						Link a custom prompt to override. Edits to the linked
						prompt take effect on the next iteration without
						restarting the loop.
					</p>
				{/if}
			{:else}
				<p class="empty">
					This solver has no linked prompt. Its behavior is determined by the orchestration loop body and its <code>default_config</code>.
				</p>
			{/if}
		</div>
	{:else}
		<div class="config-tab">
			{#if !selected}
				<p class="empty">Pick a {slotLabel.toLowerCase()} first.</p>
			{:else if configEntries.length === 0}
				<p class="empty">No <code>default_config</code> entries.</p>
			{:else}
				<dl class="facts kv">
					{#each configEntries as [k, v] (k)}
						<dt>{k}</dt>
						<dd>{typeof v === "object" ? JSON.stringify(v) : String(v)}</dd>
					{/each}
				</dl>
			{/if}
			{#if selected}
				<div class="actions">
					<button
						type="button"
						class="link-action"
						onclick={openAgentInLibrary}
						data-testid={`${testidPrefix}-edit-config-in-library`}
					>edit config in Library →</button>
				</div>
			{/if}
		</div>
	{/if}
</EvolveSlotDetail>

<style>
	.overview, .prompt-tab, .config-tab { display: grid; gap: 12px; }

	.picker-row { display: grid; gap: 4px; }
	.picker-label {
		font-family: var(--font-mono);
		font-size: 10.5px;
		text-transform: lowercase;
		letter-spacing: 0.04em;
		color: var(--text-muted);
	}

	.facts {
		display: grid;
		grid-template-columns: 100px 1fr;
		gap: 4px 12px;
		margin: 0;
		font-family: var(--font-mono);
		font-size: 11px;
	}
	.facts :global(dt) {
		color: var(--text-muted);
		text-transform: lowercase;
	}
	.facts :global(dd) {
		margin: 0;
		color: var(--text-primary);
		word-break: break-word;
	}
	.facts.kv :global(dt) { font-size: 10px; }
	.facts.kv :global(dd) { word-break: break-all; }

	.muted { color: var(--text-muted); }

	.empty {
		margin: 0;
		padding: 16px 4px;
		color: var(--text-muted);
		font-size: 11px;
		line-height: 1.5;
	}
	.empty code {
		font-family: var(--font-mono);
		font-size: 10.5px;
		padding: 1px 4px;
		background: var(--surface-2);
		border-radius: 2px;
	}

	.actions {
		display: flex;
		gap: 12px;
		padding-top: 4px;
		border-top: 1px solid var(--border-soft);
	}
	.link-action {
		background: transparent;
		border: 0;
		padding: 0;
		font-family: var(--font-mono);
		font-size: 10.5px;
		color: var(--accent);
		cursor: pointer;
	}
	.link-action:hover { text-decoration: underline; }
	.link-action:focus-visible { outline: 1px solid var(--accent); outline-offset: 2px; }

	.prompt-meta {
		display: flex;
		justify-content: space-between;
		align-items: baseline;
		gap: 8px;
	}
	.prompt-name {
		font-family: var(--font-mono);
		font-size: 11px;
		color: var(--text-primary);
	}

	/* Lifted from VersionDetail's body styles so the preview reads as
	   the same artifact you'd see in PromptsView. */
	.body {
		background: transparent;
		padding: 8px 0 0;
		font-family: var(--font-mono);
		font-size: 11px;
		line-height: 1.55;
		max-height: 320px;
		overflow: auto;
		white-space: pre-wrap;
		margin: 0;
		color: var(--text-primary);
	}

	.form-err {
		margin: 8px 0 0;
		padding: 6px 8px;
		font-size: 10.5px;
		color: var(--status-error);
		border-left: 2px solid var(--status-error);
	}
	.footnote {
		margin: 8px 0 0;
		padding: 6px 8px;
		font-size: 10.5px;
		color: var(--text-muted);
		line-height: 1.4;
		border-left: 2px solid var(--border-soft);
	}
</style>
