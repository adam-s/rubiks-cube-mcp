<script lang="ts">
	import * as Dialog from "$lib/components/ui/dialog";
	import { Button } from "$lib/components/ui/button";
	import { ui } from "$lib/stores/ui.svelte";
	import { humanizeApiError } from "$lib/api";
	import { workspaceStore } from "$lib/assets/WorkspaceStore";
	import { log, logErr } from "$lib/debug";

	// Mirrors NewWorkspaceDialog's pattern: bits-ui Dialog driven by a
	// ui.* state, Cancel + destructive primary action in Dialog.Footer.
	// The target workspace id lives on `ui.deleteWorkspaceTarget` rather
	// than a boolean — the dialog needs to know WHICH workspace, and a
	// pair of (open: bool, target: string|null) variables would let them
	// drift out of sync (target stale after a previous open). One state
	// variable with target=null sentinel keeps the surface honest.
	let submitting = $state(false);
	let error = $state<string | null>(null);

	const open = $derived(ui.deleteWorkspaceTarget !== null);
	const targetId = $derived(ui.deleteWorkspaceTarget);

	$effect(() => {
		// Reset on every open so a fresh attempt doesn't show a stale
		// error from a prior failed delete.
		if (ui.deleteWorkspaceTarget !== null) {
			submitting = false;
			error = null;
		}
	});

	async function onConfirm() {
		const wid = ui.deleteWorkspaceTarget;
		if (!wid) return;
		submitting = true;
		error = null;
		log("DeleteWorkspaceDialog.confirm", "delete start", () => ({ id: wid }));
		try {
			const res = await workspaceStore.delete(wid);
			log("DeleteWorkspaceDialog.confirm", "ok", () => ({ id: wid, res }));
			// If the user was sitting on a run inside the doomed workspace,
			// move them off it. Setting workspace to "default" triggers the
			// store's clear-on-change logic and frees focus/run/session.
			if (ui.selectedWorkspaceId === wid) {
				ui.selectedWorkspaceId = "default";
			}
			ui.bumpReload();
			ui.deleteWorkspaceTarget = null;
		} catch (e) {
			error = humanizeApiError(e);
			logErr("DeleteWorkspaceDialog.confirm", "failed", e);
		} finally {
			submitting = false;
		}
	}

	function onCancel() {
		ui.deleteWorkspaceTarget = null;
	}
</script>

<Dialog.Root {open} onOpenChange={(v) => { if (!v) ui.deleteWorkspaceTarget = null; }}>
	<Dialog.Content class="sm:max-w-md" data-testid="delete-workspace-dialog">
		<Dialog.Header>
			<Dialog.Title>Delete workspace</Dialog.Title>
		</Dialog.Header>

		<div class="grid gap-3 text-xs">
			<p>
				Delete <span class="font-mono text-sm" data-testid="delete-workspace-name">{targetId}</span>?
			</p>
			<p class="text-muted-foreground">
				This permanently removes the workspace and everything it contains:
				sessions, runs, prompts, and agents. Any active runs in this
				workspace will be cancelled first. This cannot be undone.
			</p>

			{#if error}
				<p class="text-destructive" data-testid="delete-workspace-error">{error}</p>
			{/if}
		</div>

		<Dialog.Footer>
			<Button variant="outline" onclick={onCancel} data-testid="delete-workspace-cancel">Cancel</Button>
			<Button
				variant="destructive"
				onclick={onConfirm}
				disabled={submitting}
				data-testid="delete-workspace-confirm"
			>{submitting ? "Deleting…" : "Delete workspace"}</Button>
		</Dialog.Footer>
	</Dialog.Content>
</Dialog.Root>
