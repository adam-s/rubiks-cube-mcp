<script lang="ts">
	import * as Dialog from "$lib/components/ui/dialog";
	import { Button } from "$lib/components/ui/button";
	import type { Prompt } from "$lib/api";
	import { promptStore } from "$lib/assets/PromptStore";
	import { ui } from "$lib/stores/ui.svelte";

	interface Props {
		open: boolean;
		setOpen: (v: boolean) => void;
		promptId: string;
		initialBody?: string;
		onCreated?: (p: Prompt) => void;
	}
	let { open = $bindable(), setOpen, promptId, initialBody = "", onCreated }: Props = $props();

	let body = $state("");
	let submitting = $state(false);
	let error = $state<string | null>(null);

	$effect(() => { body = initialBody; });

	async function onSubmit() {
		submitting = true;
		error = null;
		try {
			const ws = ui.selectedWorkspaceId ?? "default";
			const p = await promptStore.put({ workspace: ws, prompt: { id: promptId, body } });
			onCreated?.(p);
			// Notify other surfaces (PromptDetail in the prompts view,
			// WorkspaceTree, the wizard's pickers) that the prompts list
			// changed. Without this, those surfaces show a stale version
			// count until the user navigates away and back.
			ui.bumpReload();
			setOpen(false);
		} catch (e) {
			error = (e as Error).message;
		} finally {
			submitting = false;
		}
	}
</script>

<Dialog.Root bind:open>
	<Dialog.Content data-testid="new-version-dialog">
		<Dialog.Header>
			<Dialog.Title>New prompt version</Dialog.Title>
		</Dialog.Header>
		<div class="grid gap-2 text-xs">
			<label class="grid gap-1">
				<span class="text-muted-foreground">Body</span>
				<textarea
					bind:value={body}
					rows="6"
					class="border-border bg-background rounded-md border px-2 py-1 font-mono"
					data-testid="new-version-body"
				></textarea>
			</label>
			{#if error}<p class="text-destructive">{error}</p>{/if}
		</div>
		<Dialog.Footer>
			<Button variant="outline" onclick={() => setOpen(false)}>Cancel</Button>
			<Button onclick={onSubmit} disabled={submitting} data-testid="new-version-submit">Save version</Button>
		</Dialog.Footer>
	</Dialog.Content>
</Dialog.Root>
