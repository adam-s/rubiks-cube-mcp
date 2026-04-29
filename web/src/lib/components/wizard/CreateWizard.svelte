<script lang="ts">
	import * as Dialog from "$lib/components/ui/dialog";
	import type { Agent, Prompt, PromptListItem } from "$lib/api";
	import { agentStore } from "$lib/assets/AgentStore";
	import { promptStore } from "$lib/assets/PromptStore";
	import { ui } from "$lib/stores/ui.svelte";
	import Stepper from "./Stepper.svelte";
	import PromptStep from "./PromptStep.svelte";
	import AgentStep from "./AgentStep.svelte";
	import RunStep from "./RunStep.svelte";

	let prompts = $state<PromptListItem[]>([]);
	let agents = $state<Agent[]>([]);
	// Full Prompt (with versions[]) for the active prompt — needed to
	// resolve the *actual* version being launched (ui.activePromptVersionId)
	// to its version number for display. PromptListItem.version is always
	// the head version, so using it in the summary lies whenever a non-head
	// version is pinned.
	let selectedFullPrompt = $state<Prompt | null>(null);
	let loadError = $state<string | null>(null);

	$effect(() => {
		if (!ui.wizardOpen) return;
		const ws = ui.selectedWorkspaceId;
		// Reload trigger: each step calls ui.bumpReload() after creating a
		// prompt/agent, so the next step's pickers (and the final RunStep
		// derived lookup) see the freshly-minted artifact rather than a
		// stale cache from the wizardOpen=true tick.
		void ui.reloadVersion;
		if (!ws) return;
		let cancelled = false;
		loadError = null;
		Promise.all([
			promptStore.list({ workspace: ws }),
			agentStore.list({ workspace: ws }),
		]).then(([p, a]) => {
			if (cancelled) return;
			prompts = p;
			agents = a;
			// Self-heal stale active-context: if ui.activePromptId or
			// ui.activeAgentId points to something no longer in the workspace
			// (deleted prompt/agent, cross-workspace leak), clear it AND snap
			// the wizard step back to the earliest unsatisfied step. Without
			// this, the user lands on step 3 with a "—" Prompt summary, a
			// disabled Launch button, and no obvious recovery — they have to
			// figure out the activePromptId is stale.
			if (ui.activePromptId && !p.some((x) => x.id === ui.activePromptId)) {
				ui.activePromptId = null;
				if (ui.wizardStep !== "prompt") ui.wizardStep = "prompt";
			}
			if (ui.activeAgentId && !a.some((x) => x.id === ui.activeAgentId)) {
				ui.activeAgentId = null;
				if (ui.wizardStep === "run") ui.wizardStep = "agent";
			}
		}).catch((e) => {
			if (!cancelled) loadError = (e as Error).message;
		});
		return () => { cancelled = true; };
	});

	const selectedPrompt = $derived.by<PromptListItem | null>(() => {
		const pid = ui.activePromptId;
		if (!pid) return null;
		return prompts.find((p) => p.id === pid) ?? null;
	});
	const selectedAgent = $derived.by<Agent | null>(() => {
		const aid = ui.activeAgentId;
		if (!aid) return null;
		return agents.find((a) => a.id === aid) ?? null;
	});

	// Fetch the full Prompt for the active prompt so we can resolve
	// ui.activePromptVersionId → its actual version number. Without this
	// the summary/breadcrumb show the head version (PromptListItem.version)
	// even when a non-head version is what will actually launch — which
	// silently misled the user about which version a run was using.
	$effect(() => {
		const pid = ui.activePromptId;
		const ws = ui.selectedWorkspaceId;
		void ui.reloadVersion;
		if (!pid || !ws) {
			selectedFullPrompt = null;
			return;
		}
		let cancelled = false;
		promptStore.get(pid, { workspace: ws })
			.then((p) => { if (!cancelled) selectedFullPrompt = p; })
			.catch(() => { if (!cancelled) selectedFullPrompt = null; });
		return () => { cancelled = true; };
	});

	// The version number that will actually be launched. Resolves
	// ui.activePromptVersionId against the full prompt's versions; falls
	// back to head if the pin is missing or stale, and finally to the
	// PromptListItem snapshot if the full prompt hasn't loaded yet.
	const selectedVersionN = $derived.by<number | null>(() => {
		if (selectedFullPrompt) {
			const vid = ui.activePromptVersionId ?? selectedFullPrompt.head_version_id;
			const v = selectedFullPrompt.versions.find((x) => x.id === vid);
			if (v) return v.version;
		}
		return selectedPrompt?.version ?? null;
	});

	const stepDefs = $derived([
		{
			key: "prompt" as const,
			label: "Prompt",
			value: selectedPrompt
				? `${selectedPrompt.name}${selectedVersionN != null ? ` · v${selectedVersionN}` : ""}`
				: null,
		},
		{ key: "agent" as const, label: "Agent", value: selectedAgent?.name ?? null },
		{ key: "run" as const, label: "Run", value: null },
	]);

	// Step titles speak in user-action language ("Choose…", "Set…") rather
	// than artifact language ("New prompt"), so the dialog header reads as
	// instruction, not as a label for the form below.
	const stepTitle = $derived.by(() => {
		if (ui.wizardStep === "prompt") return prompts.length > 0 ? "Choose a prompt" : "Write a new prompt";
		if (ui.wizardStep === "agent") return agents.length > 0 ? "Choose an agent" : "Set up a new agent";
		return "Set run options & launch";
	});

	function stateOf(s: "prompt" | "agent" | "run"): "locked" | "active" | "done" | "pending" {
		if (s === ui.wizardStep) return "active";
		// "locked" = step is satisfied but not the current focus. Same as
		// "done" semantically here, but we use "locked" when an active
		// context pre-filled the step rather than the user having walked
		// through it. The visual cue is the same; the label hint differs.
		const idx = stepDefs.findIndex((x) => x.key === s);
		const cur = stepDefs.findIndex((x) => x.key === ui.wizardStep);
		if (idx < cur) {
			if (s === "prompt" && ui.activePromptId) return "locked";
			if (s === "agent" && ui.activeAgentId) return "locked";
			return "done";
		}
		return "pending";
	}

	function onStepClick(s: "prompt" | "agent" | "run") {
		// Allow going back to a prior step. Forward jumps are blocked
		// (Stepper disables pending steps).
		ui.wizardStep = s;
	}

	function onPromptCommit(args: { prompt_id: string; prompt_version_id?: string; advance: boolean }) {
		if (args.advance) {
			ui.wizardStep = "agent";
		} else {
			ui.wizardOpen = false;
		}
	}
	function onAgentCommit(args: { agent_id: string; advance: boolean }) {
		if (args.advance) {
			ui.wizardStep = "run";
		} else {
			ui.wizardOpen = false;
		}
	}
	function onLaunched() {
		ui.wizardOpen = false;
	}
</script>

<Dialog.Root open={ui.wizardOpen} onOpenChange={(v) => (ui.wizardOpen = v)}>
	<Dialog.Content class="sm:max-w-xl" data-testid="create-wizard">
		<Dialog.Header>
			<Dialog.Title data-testid="wizard-title">{stepTitle}</Dialog.Title>
			{#if selectedPrompt || selectedAgent}
				<p class="breadcrumb" data-testid="wizard-breadcrumb">
					{#if selectedPrompt}<span class="bc-piece">{selectedPrompt.name} <span class="bc-ver">v{selectedVersionN ?? selectedPrompt.version}</span></span>{/if}
					{#if selectedPrompt && selectedAgent}<span class="bc-sep">·</span>{/if}
					{#if selectedAgent}<span class="bc-piece">{selectedAgent.name}{selectedAgent.model ? ` / ${selectedAgent.model}` : ""}</span>{/if}
				</p>
			{/if}
		</Dialog.Header>

		<Stepper steps={stepDefs} current={ui.wizardStep} {stateOf} onClick={onStepClick} />

		{#if loadError}
			<p class="err" data-testid="wizard-load-error">{loadError}</p>
		{/if}

		{#if ui.wizardStep === "prompt"}
			<PromptStep {prompts} onCommit={onPromptCommit} />
		{:else if ui.wizardStep === "agent"}
			<AgentStep
				{agents}
				prompt_id={ui.activePromptId ?? ""}
				onCommit={onAgentCommit}
				onBack={() => (ui.wizardStep = "prompt")}
			/>
		{:else if ui.wizardStep === "run"}
			<RunStep
				agent={selectedAgent}
				prompt={selectedPrompt}
				prompt_version_id={ui.activePromptVersionId}
				prompt_version_n={selectedVersionN}
				onBack={() => (ui.wizardStep = "agent")}
				{onLaunched}
			/>
		{/if}
	</Dialog.Content>
</Dialog.Root>

<style>
	.err { color: var(--status-error); font-size: 11px; padding: 4px 0; }
	.breadcrumb {
		font-family: var(--font-mono);
		font-size: 11px;
		color: var(--text-muted);
		padding: 2px 0 0;
		margin: 0;
		display: flex; gap: 6px; flex-wrap: wrap;
	}
	.bc-piece { color: var(--text-secondary); }
	.bc-sep { color: var(--text-muted); }
	.bc-ver { color: var(--text-muted); }
</style>
