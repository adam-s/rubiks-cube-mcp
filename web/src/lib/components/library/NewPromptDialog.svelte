<script lang="ts">
	import * as Dialog from "$lib/components/ui/dialog";
	import { Button } from "$lib/components/ui/button";
	import { Input } from "$lib/components/ui/input";
	import type { Prompt } from "$lib/api";
	import { promptStore } from "$lib/assets/PromptStore";
	import { ui } from "$lib/stores/ui.svelte";

	interface Props {
		open: boolean;
		setOpen: (v: boolean) => void;
		onCreated?: (p: Prompt) => void;
	}
	let { open = $bindable(), setOpen, onCreated }: Props = $props();

	let name = $state("");
	let body = $state("");
	let tags = $state("");
	let submitting = $state(false);
	let error = $state<string | null>(null);

	async function onSubmit() {
		submitting = true;
		error = null;
		try {
			const ws = ui.selectedWorkspaceId ?? "default";
			const t = tags.split(",").map((s) => s.trim()).filter(Boolean);
			const p = await promptStore.put({ workspace: ws, prompt: { name, body, tags: t } });
			onCreated?.(p);
			name = ""; body = ""; tags = "";
			setOpen(false);
		} catch (e) {
			error = (e as Error).message;
		} finally {
			submitting = false;
		}
	}
</script>

<Dialog.Root bind:open>
	<Dialog.Content data-testid="new-prompt-dialog">
		<Dialog.Header>
			<Dialog.Title>New prompt</Dialog.Title>
		</Dialog.Header>
		<div class="grid gap-2 text-xs">
			<label class="grid gap-1">
				<span class="text-muted-foreground">Name</span>
				<Input bind:value={name} data-testid="new-prompt-name" />
			</label>
			<label class="grid gap-1">
				<span class="text-muted-foreground">Body</span>
				<textarea
					bind:value={body}
					rows="4"
					class="border-border bg-background rounded-md border px-2 py-1 font-mono"
					data-testid="new-prompt-body"
				></textarea>
			</label>
			<label class="grid gap-1">
				<span class="text-muted-foreground">Tags (comma-separated)</span>
				<Input bind:value={tags} />
			</label>
			{#if error}<p class="text-destructive">{error}</p>{/if}
		</div>
		<Dialog.Footer>
			<Button variant="outline" onclick={() => setOpen(false)}>Cancel</Button>
			<Button onclick={onSubmit} disabled={submitting} data-testid="new-prompt-submit">Create</Button>
		</Dialog.Footer>
	</Dialog.Content>
</Dialog.Root>
