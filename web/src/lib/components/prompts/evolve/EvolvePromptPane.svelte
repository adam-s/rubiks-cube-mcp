<script lang="ts">
	// Detail pane for the Prompt slot. Shows the target prompt's body
	// (read-only preview), with a version selector so the user can
	// evolve from a historical version, not just head. Links out to
	// PromptsView for actual editing.
	import type { Prompt } from "$lib/api";
	import EvolveSlotDetail from "./EvolveSlotDetail.svelte";
	import { ui } from "$lib/stores/ui.svelte";
	import { timeago } from "$lib/format";

	interface Props {
		prompt: Prompt | null;
		// versionId === null defaults to head; setting it pins the loop
		// to a specific historical version. Independent of prompt.head_version_id.
		versionId: string | null;
		onVersionChange: (id: string | null) => void;
	}
	let { prompt, versionId, onVersionChange }: Props = $props();

	const sortedVersions = $derived(
		prompt ? [...prompt.versions].sort((a, b) => b.version - a.version) : [],
	);
	const effectiveVersionId = $derived(versionId ?? prompt?.head_version_id ?? null);
	const selectedVersion = $derived(
		sortedVersions.find((v) => v.id === effectiveVersionId) ?? null,
	);

	function openInPromptsView() {
		if (!prompt) return;
		// Evolve operates on the target prompt being optimized — land
		// on the target tab.
		ui.viewMode = "prompts";
		ui.focusPromptOfKind("target", prompt.id);
		ui.evolveDialogOpen = false;
	}

	function onPickVersion(e: Event) {
		const target = e.target as HTMLSelectElement;
		// "head" sentinel means "follow head", i.e. null. Picking an
		// explicit id pins.
		onVersionChange(target.value === "head" ? null : target.value);
	}
</script>

<EvolveSlotDetail
	crumbs={[prompt ? `Prompt · ${prompt.name}` : "Prompt · none"]}
	testid="evolve-prompt-pane"
>
	{#if !prompt}
		<p class="empty">No prompt selected.</p>
	{:else}
		<div class="row">
			<label class="version-row">
				<span class="version-label">Evolve from version</span>
				<select
					class="version-select"
					value={versionId ?? "head"}
					onchange={onPickVersion}
					data-testid="evolve-prompt-version"
				>
					<option value="head">v{prompt.versions.find((v) => v.id === prompt.head_version_id)?.version ?? "?"} (head)</option>
					{#each sortedVersions as v (v.id)}
						{#if v.id !== prompt.head_version_id}
							<option value={v.id}>v{v.version} · {timeago(v.created_ns)}</option>
						{/if}
					{/each}
				</select>
			</label>
			<button
				type="button"
				class="link-action"
				onclick={openInPromptsView}
				data-testid="evolve-prompt-open-in-view"
			>edit in PromptsView →</button>
		</div>
		<pre class="body" data-testid="evolve-prompt-body">{selectedVersion?.body ?? ""}</pre>
		<p class="footnote">
			The coach starts here and rewrites this body iteration by iteration.
			Each successful iteration creates a new prompt version.
		</p>
	{/if}
</EvolveSlotDetail>

<style>
	.row {
		display: flex;
		justify-content: space-between;
		align-items: end;
		gap: 12px;
	}
	.version-row {
		display: grid;
		gap: 4px;
		min-width: 0;
	}
	.version-label {
		font-family: var(--font-mono);
		font-size: 10.5px;
		text-transform: lowercase;
		letter-spacing: 0.04em;
		color: var(--text-muted);
	}
	.version-select {
		height: 28px;
		padding: 0 8px;
		background: var(--surface-1);
		border: 1px solid var(--border-element);
		border-radius: 4px;
		color: var(--text-primary);
		font-family: var(--font-mono);
		font-size: 11px;
		min-width: 200px;
	}
	.link-action {
		background: transparent;
		border: 0;
		padding: 0 0 4px 0;
		font-family: var(--font-mono);
		font-size: 10.5px;
		color: var(--accent);
		cursor: pointer;
		flex-shrink: 0;
	}
	.link-action:hover { text-decoration: underline; }

	.body {
		background: transparent;
		margin: 12px 0 0;
		padding: 8px 10px;
		font-family: var(--font-mono);
		font-size: 11px;
		line-height: 1.55;
		max-height: 280px;
		overflow: auto;
		white-space: pre-wrap;
		color: var(--text-primary);
		background-color: var(--surface-2);
		border-radius: 3px;
	}

	.empty {
		margin: 0;
		padding: 16px 4px;
		color: var(--text-muted);
		font-size: 11px;
	}
	.footnote {
		margin: 12px 0 0;
		padding: 6px 8px;
		font-size: 10.5px;
		color: var(--text-muted);
		line-height: 1.4;
		border-left: 2px solid var(--border-soft);
	}
</style>
