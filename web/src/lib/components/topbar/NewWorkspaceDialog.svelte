<script lang="ts">
	import * as Dialog from "$lib/components/ui/dialog";
	import { Button } from "$lib/components/ui/button";
	import { Input } from "$lib/components/ui/input";
	import { ui } from "$lib/stores/ui.svelte";
	import { humanizeApiError } from "$lib/api";
	import { workspaceStore } from "$lib/assets/WorkspaceStore";
	import { log, logErr } from "$lib/debug";

	// Same dialog pattern as LauncherDialog: bits-ui Dialog.Root driven by
	// a ui.* boolean, Cancel/primary action in Dialog.Footer. Earlier this
	// was an inline input in the workspace switcher menu, which broke for
	// two reasons: (1) clicking the menu trigger detached the click target
	// before document-level handlers ran, closing the menu and rendering
	// nothing; (2) Escape set creating=false, but the input's onblur then
	// fired commitCreate and POSTed the create anyway, defeating the
	// cancel. A modal Dialog sidesteps both by living outside the menu's
	// DOM and owning its own Escape semantics.
	let id = $state("");
	let submitting = $state(false);
	let error = $state<string | null>(null);

	$effect(() => {
		// Reset state every time the dialog opens. Without this, a typed
		// id would persist across opens (close → reopen shows the prior
		// value), and a stale error from a prior attempt would still be
		// visible. Tying the reset to the open transition keeps the
		// component instance reusable.
		if (ui.newWorkspaceDialogOpen) {
			id = "";
			error = null;
			submitting = false;
		}
	});

	async function onSubmit() {
		const wid = id.trim();
		if (!wid) {
			error = "id required";
			return;
		}
		submitting = true;
		error = null;
		log("NewWorkspaceDialog.submit", "create start", () => ({ id: wid }));
		try {
			await workspaceStore.create({ id: wid, name: wid });
			ui.selectedWorkspaceId = wid;
			ui.bumpReload();
			ui.newWorkspaceDialogOpen = false;
			log("NewWorkspaceDialog.submit", "ok", () => ({ id: wid }));
		} catch (e) {
			error = humanizeApiError(e);
			logErr("NewWorkspaceDialog.submit", "failed", e);
		} finally {
			submitting = false;
		}
	}

	function onCancel() {
		ui.newWorkspaceDialogOpen = false;
	}
</script>

<Dialog.Root open={ui.newWorkspaceDialogOpen} onOpenChange={(v) => (ui.newWorkspaceDialogOpen = v)}>
	<Dialog.Content class="sm:max-w-sm" data-testid="new-workspace-dialog">
		<Dialog.Header>
			<Dialog.Title>New workspace</Dialog.Title>
		</Dialog.Header>

		<div class="grid gap-3 text-xs">
			<label class="grid gap-1">
				<span class="text-muted-foreground">id</span>
				<Input
					bind:value={id}
					placeholder="my-workspace"
					data-testid="new-workspace-id"
					disabled={submitting}
					onkeydown={(e) => { if (e.key === "Enter") { e.preventDefault(); void onSubmit(); } }}
				/>
				<span class="text-muted-foreground text-[10px]">
					letters, digits, dot, underscore, hyphen — up to 128 chars
				</span>
			</label>

			{#if error}
				<p class="text-destructive" data-testid="new-workspace-error">{error}</p>
			{/if}
		</div>

		<Dialog.Footer>
			<Button variant="outline" onclick={onCancel} data-testid="new-workspace-cancel">Cancel</Button>
			<Button
				onclick={onSubmit}
				disabled={submitting || !id.trim()}
				data-testid="new-workspace-submit"
			>{submitting ? "Creating…" : "Create workspace"}</Button>
		</Dialog.Footer>
	</Dialog.Content>
</Dialog.Root>
