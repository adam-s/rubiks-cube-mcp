<script lang="ts">
	import { ApiError, type RunNotes } from "$lib/api";
	import { runStore } from "$lib/assets/RunStore";
	import { timeago } from "$lib/format";

	interface Props { run_id: string; workspace: string; session_id: string; }
	let { run_id, workspace, session_id }: Props = $props();

	let notes = $state<RunNotes | null>(null);
	let label = $state("");
	let tagInput = $state("");
	let tags = $state<string[]>([]);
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
				tags = [...(n.tags ?? [])];
				error = null;
			})
			.catch((e) => {
				if (cancelled) return;
				// 404 means "no notes yet" — surface as an empty record so the
				// PUT-to-create path on edit can succeed without showing a raw
				// HTTP error to the user.
				if (e instanceof ApiError && e.status === 404) {
					notes = { run_id: id, label: "", tags: [], score: null, comments: [], updated_ns: 0 };
					label = "";
					tags = [];
					error = null;
					return;
				}
				error = (e as Error).message;
			});
		return () => { cancelled = true; };
	});

	async function persist(partial: Partial<RunNotes>) {
		const cur = notes ?? { run_id, label: "", tags: [], score: null, comments: [], updated_ns: 0 };
		const body: Partial<RunNotes> = {
			label: cur.label,
			tags: cur.tags,
			score: cur.score,
			comments: cur.comments,
			...partial,
		};
		try {
			const out = await runStore.updateNotes(workspace, session_id, run_id, body);
			notes = out;
		} catch (e) {
			error = (e as Error).message;
		}
	}

	function onLabelBlur() {
		if (!notes) return;
		if (label === notes.label) return;
		void persist({ label });
	}

	function addTagFromInput() {
		const raw = tagInput.trim();
		if (!raw) return;
		// Lowercase + 32-char cap (matches backend) so "Foo" and "foo" dedupe.
		const parts = raw
			.split(",")
			.map((s) => s.trim().toLowerCase().slice(0, 32))
			.filter(Boolean);
		const seen = new Set<string>();
		const next: string[] = [];
		for (const t of [...tags, ...parts]) {
			if (seen.has(t)) continue;
			seen.add(t);
			next.push(t);
		}
		const changed = next.length !== tags.length || next.some((t, i) => t !== tags[i]);
		tags = next;
		tagInput = "";
		if (changed) void persist({ tags: next });
	}

	function onTagKey(e: KeyboardEvent) {
		if (e.key === "Enter" || e.key === ",") {
			e.preventDefault();
			addTagFromInput();
		}
	}

	function removeTag(t: string) {
		tags = tags.filter((x) => x !== t);
		void persist({ tags });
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
		const cur = notes ?? { run_id, label: "", tags: [], score: null, comments: [], updated_ns: 0 };
		const next = [...(cur.comments ?? []), { ts_ns: Date.now() * 1e6, author: "user", body }];
		commentBody = "";
		await persist({ comments: next });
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
		<span>tags</span>
		<div class="tagline">
			{#each tags as t, i (t)}
				<button
					type="button"
					class="tag"
					onclick={() => removeTag(t)}
					data-testid="notes-tag"
					title="remove"
				>{t}</button>{#if i < tags.length - 1}<span class="comma">,</span>{/if}
			{/each}
			<input
				type="text"
				class="bare tag-input"
				placeholder={tags.length === 0 ? "tag" : ""}
				bind:value={tagInput}
				onkeydown={onTagKey}
				onblur={addTagFromInput}
				data-testid="notes-tag-input"
			/>
		</div>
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
