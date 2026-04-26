<script lang="ts">
	import { getPrompt, type Prompt } from "$lib/api";
	import { Badge } from "$lib/components/ui/badge";
	import { Button } from "$lib/components/ui/button";
	import { ui } from "$lib/stores/ui.svelte";
	import { timeago } from "$lib/format";
	// eslint-disable-next-line @typescript-eslint/no-explicit-any
	let NewVersionDialog = $state<any>(null);

	interface Props {
		prompt_id: string;
		project: string;
	}
	let { prompt_id, project }: Props = $props();

	let prompt = $state<Prompt | null>(null);
	let error = $state<string | null>(null);
	let selectedVersionId = $state<string | null>(null);
	let showAll = $state(false);
	let versionDialogOpen = $state(false);
	let reload = $state(0);

	$effect(() => {
		if (versionDialogOpen && !NewVersionDialog) {
			import("$lib/components/library/NewVersionDialog.svelte").then((m) => (NewVersionDialog = m.default));
		}
	});

	$effect(() => {
		const id = prompt_id;
		const p = project;
		void reload;
		let cancelled = false;
		getPrompt(p, id)
			.then((r) => {
				if (cancelled) return;
				prompt = r;
				selectedVersionId = r.head_version_id;
			})
			.catch((e) => { if (!cancelled) error = (e as Error).message; });
		return () => { cancelled = true; };
	});

	const versions = $derived(prompt ? [...prompt.versions].sort((a, b) => b.version - a.version) : []);
	const selected = $derived(versions.find((v) => v.id === selectedVersionId) ?? versions[0] ?? null);
	const headVersion = $derived(versions.find((v) => v.id === prompt?.head_version_id) ?? null);
	const bodyPreview = $derived.by(() => {
		if (!selected) return "";
		if (showAll || selected.body.length < 400) return selected.body;
		return selected.body.slice(0, 400) + "…";
	});

	function useInNewRun() {
		if (!prompt || !selected) return;
		ui.launchDialogOpen = true;
		// LauncherDialog reads selectedProjectId; prefill via ui state would need extra plumbing —
		// for now just open the dialog; user picks the prompt from the prompt select.
	}

	function onNewVersion(p: typeof prompt) {
		if (p) prompt = p;
		reload += 1;
	}
</script>

<div class="grid gap-3 p-3 text-xs" data-testid="prompt-inspector">
	{#if error}
		<p class="text-destructive">{error}</p>
	{:else if !prompt || !selected}
		<p class="text-muted-foreground">Loading prompt…</p>
	{:else}
		<div class="grid gap-1">
			<div class="text-muted-foreground uppercase tracking-wide">Prompt</div>
			<div class="font-medium">{prompt.name}</div>
			<div class="text-muted-foreground">
				v{selected.version} of {versions.length} · {timeago(selected.created_ns)}
			</div>
			{#if selected.tags?.length}
				<div class="flex flex-wrap gap-1">
					{#each selected.tags as t (t)}<Badge variant="outline">{t}</Badge>{/each}
				</div>
			{/if}
		</div>

		<div class="grid gap-1">
			<div class="text-muted-foreground uppercase tracking-wide">Versions</div>
			<ul class="grid gap-0.5" data-testid="version-list">
				{#each versions as v (v.id)}
					<li>
						<button
							type="button"
							class="flex w-full items-center justify-between rounded-md px-2 py-1 text-left hover:bg-muted"
							class:bg-muted={v.id === selectedVersionId}
							onclick={() => (selectedVersionId = v.id)}
							data-testid="version-row"
						>
							<span>v{v.version}{v.id === headVersion?.id ? " (head)" : ""}</span>
							<span class="text-muted-foreground">{timeago(v.created_ns)}</span>
						</button>
					</li>
				{/each}
			</ul>
		</div>

		<div class="grid gap-1">
			<div class="text-muted-foreground uppercase tracking-wide">Body</div>
			<pre class="border-border bg-background max-h-48 overflow-auto whitespace-pre-wrap rounded-md border p-2 font-mono text-[10px]">{bodyPreview}</pre>
			{#if selected.body.length >= 400}
				<button
					type="button"
					class="text-primary text-left underline"
					onclick={() => (showAll = !showAll)}
				>{showAll ? "show less" : "show all"}</button>
			{/if}
		</div>

		<div class="flex flex-col gap-1.5">
			<Button variant="outline" size="sm" onclick={() => (versionDialogOpen = true)} data-testid="new-version-btn">+ New version</Button>
			<Button variant="outline" size="sm" onclick={useInNewRun} data-testid="use-in-run-btn">Use in new run</Button>
		</div>
	{/if}
</div>

{#if prompt && NewVersionDialog}
	<NewVersionDialog
		bind:open={versionDialogOpen}
		setOpen={(v: boolean) => (versionDialogOpen = v)}
		promptId={prompt.id}
		initialBody={selected?.body ?? ""}
		onCreated={onNewVersion}
	/>
{/if}
