<script lang="ts">
	import * as Dialog from "$lib/components/ui/dialog";
	import { Button } from "$lib/components/ui/button";
	import { Input } from "$lib/components/ui/input";
	import { Badge } from "$lib/components/ui/badge";
	import { ui } from "$lib/stores/ui.svelte";
	import { humanizeApiError, type Agent, type LaunchSpec, type PromptListItem, type ModelInfo } from "$lib/api";
	import { agentStore } from "$lib/assets/AgentStore";
	import { promptStore } from "$lib/assets/PromptStore";
	import { runStore } from "$lib/assets/RunStore";
	import { modelRegistry, type Provider } from "$lib/assets/ModelRegistry";
	import { worstCaseCost, buildLaunchSpec, buildPricing } from "$lib/launcher/estimate";
	import { log, logErr } from "$lib/debug";
	import { onMount, onDestroy } from "svelte";

	try { log("LauncherDialog.scriptTop", "script body entered", () => ({ open: ui.launchDialogOpen })); } catch (e) { try { logErr("LauncherDialog.scriptTop", "log failed", e); } catch {} }
	try { log("LauncherDialog.imports", "imports resolved", () => ({ Dialog: typeof Dialog, hasRoot: typeof (Dialog as any)?.Root, hasContent: typeof (Dialog as any)?.Content, Button: typeof Button, Input: typeof Input, Badge: typeof Badge, ui: typeof ui })); } catch (e) { try { logErr("LauncherDialog.imports", "log failed", e); } catch {} }

	// Breadcrumb: confirm Dialog.Root mounts once at app start, not on click.
	// If you see this fire on every "+ New run" click, the conditional
	// `{#if ui.launchDialogOpen}` regression has come back — see Shell.svelte.
	try { log("LauncherDialog.init", "mount", () => ({ open: ui.launchDialogOpen })); } catch (e) { try { logErr("LauncherDialog.init", "log failed", e); } catch {} }

	interface Props {
		prefill?: Partial<{
			agent_id: string;
			prompt_id: string;
			prompt_version_id: string;
		}>;
	}
	let { prefill }: Props = $props();

	let agents = $state<Agent[]>([]);
	let prompts = $state<PromptListItem[]>([]);
	let models = $state<ModelInfo[]>([]);
	let agentId = $state<string>("");
	let provider = $state<Provider>("fake");
	let model = $state<string>("");
	let promptId = $state<string>("");
	let promptVersionId = $state<string>("");
	let promptText = $state<string>("");
	let fakeScenario = $state<string>("perfect");
	let maxTurns = $state<number>(5);
	let budget = $state<number>(0.05);
	let seed = $state<number | null>(42);

	let submitting = $state(false);
	let error = $state<string | null>(null);
	let loadError = $state<string | null>(null);

	$effect(() => {
		if (!ui.launchDialogOpen) return;
		const ws = ui.selectedWorkspaceId;
		if (!ws) return;
		agentStore.list({ workspace: ws }).then((a) => (agents = a)).catch((e) => {
			console.error("LauncherDialog: failed to load agents", e);
			loadError = `Failed to load agents: ${(e as Error).message}`;
		});
		promptStore.list({ workspace: ws }).then((p) => (prompts = p)).catch((e) => {
			console.error("LauncherDialog: failed to load prompts", e);
			loadError = `Failed to load prompts: ${(e as Error).message}`;
		});
		modelRegistry.list().then((ms) => (models = ms)).catch((e) => {
			console.error("LauncherDialog: failed to load models", e);
			loadError = `Failed to load models: ${(e as Error).message}`;
		});
	});

	// Models for the currently selected provider. `fake` has a single
	// catalog entry whose id IS "fake" — letting it through the dropdown
	// silently sets `model="fake"` on the launch spec, which the harness
	// rejects (the fake driver wants no model). Filter it out instead and
	// rely on the existing fakeScenario UI to do the disambiguation.
	const providerModels = $derived(
		models.filter(
			(m) => (m.family === "openai" && provider === "openai")
				|| (m.family === "anthropic" && provider === "claude_code")
				|| (m.family === "fake" && provider === "fake"),
		),
	);

	// When provider flips, snap `model` to the first option in the new
	// family unless the current value still resolves under the new family.
	$effect(() => {
		if (provider === "fake") { model = ""; return; }
		if (providerModels.length === 0) return;
		if (providerModels.some((m) => m.id === model || m.aliases.includes(model))) return;
		model = providerModels[0].id;
	});

	const pricing = $derived(buildPricing(models));

	$effect(() => {
		if (!ui.launchDialogOpen) return;
		if (prefill?.agent_id) agentId = prefill.agent_id;
		if (prefill?.prompt_id) promptId = prefill.prompt_id;
		if (prefill?.prompt_version_id) promptVersionId = prefill.prompt_version_id;
	});

	const selectedAgent = $derived(agents.find((a) => a.id === agentId) ?? null);
	const selectedPrompt = $derived(prompts.find((p) => p.id === promptId) ?? null);

	$effect(() => {
		if (!selectedAgent) return;
		const cfg = selectedAgent.default_config ?? {};
		if (typeof cfg.max_turns === "number") maxTurns = cfg.max_turns as number;
		if (typeof cfg.budget === "number") budget = cfg.budget as number;
	});

	const effectiveModel = $derived(selectedAgent?.model ?? model ?? null);
	const effectivePromptText = $derived(promptText || (selectedPrompt?.name ?? "") + " v" + (selectedPrompt?.version ?? ""));

	const singleEstimate = $derived(
		worstCaseCost({ model: effectiveModel, prompt: effectivePromptText, turns: maxTurns, pricing })
	);

	function buildSpec(): LaunchSpec {
		return buildLaunchSpec({
			workspace: ui.selectedWorkspaceId ?? "default",
			agentId,
			provider,
			model,
			promptId,
			promptVersionId,
			promptText,
			fakeScenario,
			maxTurns,
			budget,
			seed,
		});
	}

	// (humanizeError used to live here; lifted to $lib/api as
	// `humanizeApiError` so NewWorkspaceDialog and any future write-path
	// surface get the same parsing — drift between dialogs would mean a
	// 403 here reads "Read-only mode" while the same 403 there reads as
	// raw JSON, which is exactly the inconsistency that prompted this.)

	async function onSubmit() {
		submitting = true;
		error = null;
		try {
			const spec = buildSpec();
			const results = await runStore.launch(spec.workspace, spec);
			if (results.length > 0) {
				const first = results[0];
				ui.focused = {
					kind: "run",
					id: first.run_id,
					session_id: first.session_id,
					workspace: first.workspace,
				};
			}
			ui.launchDialogOpen = false;
		} catch (e) {
			error = humanizeApiError(e);
		} finally {
			submitting = false;
		}
	}

	function traceRender(loc: string, msg: string, data: () => Record<string, unknown>): string {
		try { log(loc, msg, data); } catch (e) { try { logErr(loc, "log failed", e); } catch {} }
		return "";
	}

	type ComponentFn = (anchor: unknown, props: Record<string, unknown>) => unknown;
	const RawDialogRoot = Dialog.Root as unknown as ComponentFn;
	const TracedDialogRoot = ((anchor: unknown, props: Record<string, unknown>) => {
		try { log("LauncherDialog.callRoot.before", "calling Dialog.Root", () => ({ open: props?.open, propKeys: Object.keys(props ?? {}) })); } catch (e) { try { logErr("LauncherDialog.callRoot.before", "log failed", e); } catch {} }
		try {
			const result = RawDialogRoot(anchor, props);
			try { log("LauncherDialog.callRoot.after", "Dialog.Root returned", () => ({ open: props?.open })); } catch (e) { try { logErr("LauncherDialog.callRoot.after", "log failed", e); } catch {} }
			return result;
		} catch (e) {
			try { logErr("LauncherDialog.callRoot.throw", "Dialog.Root threw", e); } catch {}
			throw e;
		}
	}) as unknown as typeof Dialog.Root;
</script>

{traceRender("LauncherDialog.beforeRoot", "before Dialog.Root", () => ({ open: ui.launchDialogOpen, hasPrefill: prefill !== undefined }))}
<TracedDialogRoot open={ui.launchDialogOpen} onOpenChange={(v) => (ui.launchDialogOpen = v)}>
	{traceRender("LauncherDialog.insideRoot", "inside Dialog.Root children", () => ({ open: ui.launchDialogOpen }))}
	<Dialog.Content class="sm:max-w-lg" data-testid="launcher-dialog">
		<Dialog.Header>
			<Dialog.Title>New run</Dialog.Title>
		</Dialog.Header>

		<div class="grid gap-3 text-xs">
			<label class="grid gap-1">
				<span class="text-muted-foreground">Agent</span>
				<select
					class="border-input bg-background h-8 rounded-md border px-2 text-xs"
					bind:value={agentId}
					data-testid="agent-select"
				>
					<option value="">(none)</option>
					{#each agents as a (a.id)}
						<option value={a.id}>{a.name} · {a.model ?? a.provider}</option>
					{/each}
					<option value="__adhoc__">+ Ad-hoc</option>
				</select>
				{#if selectedAgent}
					<span class="text-muted-foreground">
						{selectedAgent.name} · {selectedAgent.model ?? selectedAgent.provider}
						{#if selectedAgent.prompt_id}
							· prompt {prompts.find((p) => p.id === selectedAgent.prompt_id)?.name ?? selectedAgent.prompt_id}
						{/if}
					</span>
				{/if}
			</label>

			{#if agentId === "__adhoc__" || !agentId}
				<div class="grid grid-cols-2 gap-2">
					<label class="grid gap-1">
						<span class="text-muted-foreground">Provider</span>
						<select bind:value={provider} class="border-input bg-background h-8 rounded-md border px-2 text-xs" data-testid="provider-select">
							<option value="fake">fake</option>
							<option value="openai">openai</option>
							<option value="claude_code">claude_code</option>
						</select>
					</label>
					<label class="grid gap-1">
						<span class="text-muted-foreground">Model</span>
						{#if provider === "fake"}
							<Input value="(none — fake driver)" disabled data-testid="model-input" />
						{:else if providerModels.length === 0}
							<Input value="(loading…)" disabled data-testid="model-input" />
						{:else}
							<select
								bind:value={model}
								class="border-input bg-background h-8 rounded-md border px-2 text-xs"
								data-testid="model-input"
							>
								{#each providerModels as m (m.id)}
									<option value={m.id}>{m.display_name} ({m.id})</option>
								{/each}
							</select>
						{/if}
					</label>
					{#if provider === "fake"}
						<label class="grid gap-1">
							<span class="text-muted-foreground">Fake scenario</span>
							<select bind:value={fakeScenario} class="border-input bg-background h-8 rounded-md border px-2 text-xs" data-testid="fake-scenario">
								<option value="perfect">perfect</option>
								<option value="hint">hint</option>
								<option value="flail">flail</option>
							</select>
						</label>
					{/if}
					<label class="grid gap-1">
						<span class="text-muted-foreground">Prompt</span>
						<select bind:value={promptId} class="border-input bg-background h-8 rounded-md border px-2 text-xs" data-testid="prompt-select">
							<option value="">(inline text)</option>
							{#each prompts as p (p.id)}
								<option value={p.id}>{p.name} v{p.version}</option>
							{/each}
						</select>
					</label>
				</div>
				{#if !promptId}
					<label class="grid gap-1">
						<span class="text-muted-foreground">Prompt text</span>
						<textarea
							bind:value={promptText}
							rows="2"
							class="border-border bg-background rounded-md border px-2 py-1 font-mono"
							data-testid="prompt-text"
						></textarea>
					</label>
				{/if}
			{/if}

			<div class="grid grid-cols-3 gap-2">
				<label class="grid gap-1">
					<span class="text-muted-foreground">Max turns</span>
					<Input type="number" bind:value={maxTurns} data-testid="max-turns" />
				</label>
				<label class="grid gap-1">
					<span class="text-muted-foreground">Budget ($)</span>
					<Input type="number" step="0.01" bind:value={budget} data-testid="budget" />
				</label>
				<label class="grid gap-1">
					<span class="text-muted-foreground">Seed</span>
					<Input type="number" bind:value={seed} data-testid="seed" />
				</label>
			</div>

			<div class="text-muted-foreground" data-testid="single-estimate">
				Worst-case estimate:
				{#if singleEstimate === null}
					<Badge variant="outline">estimate unavailable</Badge>
				{:else}
					${singleEstimate.toFixed(4)}
				{/if}
			</div>

			{#if error}
				<p class="text-destructive" data-testid="launch-error">{error}</p>
			{/if}
			{#if loadError}
				<p class="text-muted-foreground text-[11px]" data-testid="launch-load-error">{loadError}</p>
			{/if}
		</div>

		<Dialog.Footer>
			<Button variant="outline" onclick={() => (ui.launchDialogOpen = false)}>Cancel</Button>
			<Button
				onclick={onSubmit}
				disabled={submitting}
				data-testid="launch-submit"
			>
				Launch run
			</Button>
		</Dialog.Footer>
	</Dialog.Content>
</TracedDialogRoot>
{traceRender("LauncherDialog.afterRoot", "after Dialog.Root", () => ({ open: ui.launchDialogOpen }))}
