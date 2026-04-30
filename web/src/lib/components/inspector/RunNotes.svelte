<script lang="ts">
	import { ApiError, type RunNotes } from "$lib/api";
	import { runStore } from "$lib/assets/RunStore";
	import { timeago } from "$lib/format";

	interface Props { run_id: string; workspace: string; session_id: string; }
	let { run_id, workspace, session_id }: Props = $props();

	let notes = $state<RunNotes | null>(null);
	let label = $state("");
	let commentBody = $state("");
	let error = $state<string | null>(null);

	$effect(() => {
		const id = run_id;
		let cancelled = false;
		runStore.notes(workspace, session_id, id)
			.then((n) => {
				if (cancelled) return;
				notes = n;
				label = n.label ?? "";
				error = null;
			})
			.catch((e) => {
				if (cancelled) return;
				// 404 means "no notes yet" — surface as an empty record so the
				// PUT-to-create path on edit can succeed without showing a raw
				// HTTP error to the user.
				if (e instanceof ApiError && e.status === 404) {
					notes = { run_id: id, label: "", score: null, comments: [], updated_ns: 0 };
					label = "";
					error = null;
					return;
				}
				error = (e as Error).message;
			});
		return () => { cancelled = true; };
	});

	// Track the last value we asked the server to persist. Comparing
	// against this (not against `notes.label`) closes the rapid-blur
	// double-PUT window: while a first PUT is in flight, `notes.label`
	// still reflects the pre-PUT value, so a second blur in the same
	// task queue would otherwise fire a duplicate concurrent PUT.
	let lastSubmittedLabel = $state<string>("");
	$effect(() => {
		// Sync once on initial load; subsequent server confirms come
		// through `persistScalars`'s assignment to `notes`.
		if (notes && lastSubmittedLabel === "") {
			lastSubmittedLabel = notes.label ?? "";
		}
	});

	// The backend's scalar PUT replaces both fields atomically — a
	// partial body silently clobbers the absent ones with the schema
	// defaults (label="", score=null). Always send the full pair from
	// local state, regardless of which field the user actually touched.
	async function persistScalars() {
		if (!notes) return;
		const submitted = label;
		lastSubmittedLabel = submitted;
		try {
			const out = await runStore.updateScalars(workspace, session_id, run_id, {
				label: submitted,
				score: notes.score ?? null,
			});
			notes = out;
		} catch (e) {
			error = (e as Error).message;
		}
	}

	function onLabelBlur() {
		if (!notes) return;
		// Compare against last-submitted, not notes.label — `notes` only
		// updates after the prior PUT resolves, so during the round-trip
		// window two blurs would otherwise both pass `label === notes.label`
		// and fire concurrent PUTs.
		if (label === lastSubmittedLabel) return;
		void persistScalars();
	}

	// Single-developer pad: bare Enter submits a comment (no modifier needed).
	function onCommentKey(e: KeyboardEvent) {
		if (e.key === "Enter" && !e.shiftKey) {
			e.preventDefault();
			void addComment();
		}
	}

	async function addComment() {
		const body = commentBody.trim();
		if (!body) return;
		commentBody = "";
		try {
			const out = await runStore.appendComment(workspace, session_id, run_id, {
				ts_ns: Date.now() * 1e6,
				author: "user",
				body,
			});
			notes = out;
		} catch (e) {
			error = (e as Error).message;
		}
	}
</script>

<div class="dash-run-notes" data-testid="run-notes">
	{#if error}
		<div class="row"><span class="err">err</span><span class="err">{error}</span></div>
	{/if}

	<div class="row">
		<span>label</span>
		<input
			type="text"
			class="bare"
			bind:value={label}
			onblur={onLabelBlur}
			data-testid="notes-label"
		/>
	</div>

	<div class="row">
		<span>score</span>
		<span class="value muted">{notes?.score ?? "—"}</span>
	</div>

	{#if notes && notes.comments?.length}
		{#each notes.comments as c, i (i)}
			<div class="row">
				<span class="time">{timeago(c.ts_ns)}</span>
				<span class="value">{c.body}</span>
			</div>
		{/each}
	{/if}

	<div class="row">
		<span>comment</span>
		<textarea
			class="bare"
			rows="1"
			bind:value={commentBody}
			onkeydown={onCommentKey}
			placeholder=""
			data-testid="notes-comment-input"
		></textarea>
	</div>
</div>
