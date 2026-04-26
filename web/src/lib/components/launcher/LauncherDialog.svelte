<script lang="ts">
	import * as Dialog from "$lib/components/ui/dialog";
	import { Button } from "$lib/components/ui/button";
	import { Input } from "$lib/components/ui/input";
	import { Badge } from "$lib/components/ui/badge";
	import { ui } from "$lib/stores/ui.svelte";
	import type { Agent, LaunchSpec, PromptListItem } from "$lib/api";
	import { agentStore } from "$lib/assets/AgentStore";
	import { promptStore } from "$lib/assets/PromptStore";
	import { runStore } from "$lib/assets/RunStore";
	import { worstCaseCost, cartesian, buildLaunchSpec, MAX_SWEEP_COMBOS } from "$lib/launcher/estimate";

	interface Props {
		prefill?: Partial<{
			agent_id: string;
			prompt_id: string;
			prompt_version_id: string;
			mode: "single" | "sweep";
		}>;
	}
	let { prefill }: Props = $props();

	let mode = $state<"single" | "sweep">("single");
	let agents = $state<Agent[]>([]);
	let prompts = $state<PromptListItem[]>([]);
	let agentId = $state<string>("");
	let provider = $state<string>("fake");
	let model = $state<string>("");
	let promptId = $state<string>("");
	let promptVersionId = $state<string>("");
	let promptText = $state<string>("");
	let fakeScenario = $state<string>("perfect");
	let maxTurns = $state<number>(5);
	let budget = $state<number>(0.05);
	let seed = $state<number | null>(42);

	let axes = $state<{ name: string; values: string }[]>([
		{ name: "model", values: "" },
		{ name: "seed", values: "" },
	]);

	let submitting = $state(false);
	let error = $state<string | null>(null);
	let loadError = $state<string | null>(null);

	let open = $state(ui.launchDialogOpen);
	$effect(() => { open = ui.launchDialogOpen; });
	$effect(() => { ui.launchDialogOpen = open; });

	$effect(() => {
		if (!open) return;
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
	});

	$effect(() => {
		if (!open) return;
		if (prefill?.agent_id) agentId = prefill.agent_id;
		if (prefill?.prompt_id) promptId = prefill.prompt_id;
		if (prefill?.prompt_version_id) promptVersionId = prefill.prompt_version_id;
		if (prefill?.mode) mode = prefill.mode;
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
		worstCaseCost({ model: effectiveModel, prompt: effectivePromptText, turns: maxTurns })
	);

	function parseValues(raw: string): string[] {
		return raw
			.split(",")
			.map((s) => s.trim())
			.filter((s) => s.length > 0);
	}

	const axesObject = $derived.by(() => {
		const out: Record<string, string[]> = {};
		for (const a of axes) {
			const vals = parseValues(a.values);
			if (a.name && vals.length > 0) out[a.name] = vals;
		}
		return out;
	});

	const sweepCombos = $derived(cartesian(axesObject));
	const sweepCount = $derived(sweepCombos.length);

	const sweepEstimate = $derived.by(() => {
		if (sweepCount === 0) return null;
		let total = 0;
		for (const combo of sweepCombos) {
			const m = (combo.model as string) ?? effectiveModel;
			const c = worstCaseCost({ model: m, prompt: effectivePromptText, turns: maxTurns });
			if (c === null) return null;
			total += c;
		}
		return total;
	});

	function setOpen(v: boolean) {
		ui.launchDialogOpen = v;
	}

	function buildSpec(): LaunchSpec {
		return buildLaunchSpec({
			workspace: ui.selectedWorkspaceId ?? "default",
			mode,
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
			axes,
		});
	}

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
			setOpen(false);
		} catch (e) {
			error = (e as Error).message;
		} finally {
			submitting = false;
		}
	}

	function addAxis() {
		axes = [...axes, { name: "", values: "" }];
	}
	function removeAxis(i: number) {
		axes = axes.filter((_, idx) => idx !== i);
	}
</script>

<Dialog.Root bind:open>
	<Dialog.Content class="sm:max-w-lg" data-testid="launcher-dialog">
		<Dialog.Header>
			<Dialog.Title>New run</Dialog.Title>
		</Dialog.Header>

		<div class="grid gap-3 text-xs">
			<div class="flex items-center gap-3">
				<span class="text-muted-foreground">Mode:</span>
				<label class="flex items-center gap-1">
					<input type="radio" bind:group={mode} value="single" data-testid="mode-single" />
					Single
				</label>
				<label class="flex items-center gap-1">
					<input type="radio" bind:group={mode} value="sweep" data-testid="mode-sweep" />
					Sweep
				</label>
			</div>

			<label class="grid gap-1">
				<span class="text-muted-foreground">Agent</span>
				<select
					class="border-border bg-background rounded-md border px-2 py-1"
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
						<select bind:value={provider} class="border-border bg-background rounded-md border px-2 py-1" data-testid="provider-select">
							<option value="fake">fake</option>
							<option value="openai">openai</option>
							<option value="claude_code">claude_code</option>
						</select>
					</label>
					<label class="grid gap-1">
						<span class="text-muted-foreground">Model</span>
						<Input bind:value={model} placeholder="gpt-4o-mini" data-testid="model-input" />
					</label>
					{#if provider === "fake"}
						<label class="grid gap-1">
							<span class="text-muted-foreground">Fake scenario</span>
							<select bind:value={fakeScenario} class="border-border bg-background rounded-md border px-2 py-1" data-testid="fake-scenario">
								<option value="perfect">perfect</option>
								<option value="hint">hint</option>
								<option value="flail">flail</option>
							</select>
						</label>
					{/if}
					<label class="grid gap-1">
						<span class="text-muted-foreground">Prompt</span>
						<select bind:value={promptId} class="border-border bg-background rounded-md border px-2 py-1" data-testid="prompt-select">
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

			{#if mode === "single"}
				<div class="text-muted-foreground" data-testid="single-estimate">
					Worst-case estimate:
					{#if singleEstimate === null}
						<Badge variant="outline">estimate unavailable</Badge>
					{:else}
						${singleEstimate.toFixed(4)}
					{/if}
				</div>
			{:else}
				<div class="grid gap-2">
					<div class="flex items-center justify-between">
						<span class="text-muted-foreground">Axes</span>
						<Button variant="outline" size="xs" onclick={addAxis}>+ Add axis</Button>
					</div>
					{#each axes as axis, i (i)}
						<div class="flex items-center gap-2">
							<Input
								class="w-28"
								bind:value={axis.name}
								placeholder="model"
								data-testid="axis-name-{i}"
							/>
							<Input
								class="flex-1"
								bind:value={axis.values}
								placeholder="haiku-4.5, gpt-4o-mini"
								data-testid="axis-values-{i}"
							/>
							<Button variant="ghost" size="icon-sm" onclick={() => removeAxis(i)}>×</Button>
						</div>
					{/each}
					<div class="text-muted-foreground" data-testid="sweep-preview">
						{sweepCount} run{sweepCount === 1 ? "" : "s"}
						{#if sweepCount > MAX_SWEEP_COMBOS}
							<span class="text-destructive" data-testid="sweep-cap-warning">
								· over cap ({MAX_SWEEP_COMBOS})
							</span>
						{/if}
						{#if sweepCount > 0 && sweepCount <= 8}
							·
							{#each sweepCombos as c, i (i)}
								<span class="font-mono">
									{Object.entries(c).map(([k, v]) => `${k}=${v}`).join(" · ")}
								</span>{i < sweepCombos.length - 1 ? "; " : ""}
							{/each}
						{/if}
					</div>
					<div class="text-muted-foreground" data-testid="sweep-estimate">
						Worst-case total:
						{#if sweepEstimate === null}
							<Badge variant="outline">estimate unavailable</Badge>
						{:else}
							${sweepEstimate.toFixed(4)}
						{/if}
					</div>
				</div>
			{/if}

			{#if error}
				<p class="text-destructive" data-testid="launch-error">{error}</p>
			{/if}
			{#if loadError}
				<p class="text-muted-foreground text-[11px]" data-testid="launch-load-error">{loadError}</p>
			{/if}
		</div>

		<Dialog.Footer>
			<Button variant="outline" onclick={() => setOpen(false)}>Cancel</Button>
			<Button
				onclick={onSubmit}
				disabled={submitting || (mode === "sweep" && sweepCount > MAX_SWEEP_COMBOS)}
				data-testid="launch-submit"
			>
				{mode === "single" ? "Launch run" : "Launch sweep"}
			</Button>
		</Dialog.Footer>
	</Dialog.Content>
</Dialog.Root>
