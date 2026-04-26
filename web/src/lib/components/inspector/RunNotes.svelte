<script lang="ts">
	import type { RunNotes } from "$lib/api";
	import { runStore } from "$lib/assets/RunStore";

	interface Props { run_id: string; }
	let { run_id }: Props = $props();

	let notes = $state<RunNotes | null>(null);
	let label = $state("");
	let tagInput = $state("");
	let tags = $state<string[]>([]);
	let commentBody = $state("");
	let error = $state<string | null>(null);

	$effect(() => {
		const id = run_id;
		let cancelled = false;
		runStore.notes(id)
			.then((n) => {
				if (cancelled) return;
				notes = n;
				label = n.label ?? "";
				tags = [...(n.tags ?? [])];
			})
			.catch((e) => { if (!cancelled) error = (e as Error).message; });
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
			const out = await runStore.updateNotes(run_id, body);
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
		const parts = raw.split(",").map((s) => s.trim()).filter(Boolean);
		const next = Array.from(new Set([...tags, ...parts]));
		tags = next;
		tagInput = "";
		void persist({ tags: next });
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
	<div class="th">NOTES</div>
	{#if error}
		<p class="err">{error}</p>
	{/if}
	<label class="row">
		<span>label</span>
		<input
			type="text"
			bind:value={label}
			onblur={onLabelBlur}
			data-testid="notes-label"
		/>
	</label>

	<div class="row">
		<span>tags</span>
		<div class="chips">
			{#each tags as t (t)}
				<button type="button" class="chip" onclick={() => removeTag(t)} data-testid="notes-tag">{t} ×</button>
			{/each}
			<input
				type="text"
				class="chip-input"
				placeholder="tag"
				bind:value={tagInput}
				onkeydown={onTagKey}
				onblur={addTagFromInput}
				data-testid="notes-tag-input"
			/>
		</div>
	</div>

	<div class="row">
		<span>score</span>
		<span class="muted">{notes?.score ?? "—"}</span>
	</div>

	{#if notes && notes.comments?.length}
		<ul class="comments">
			{#each notes.comments as c, i (i)}
				<li class="comment">
					<span class="author">{c.author}</span>
					<span class="body">{c.body}</span>
				</li>
			{/each}
		</ul>
	{/if}

	<div class="composer">
		<textarea
			bind:value={commentBody}
			rows="2"
			placeholder="add a comment…"
			data-testid="notes-comment-input"
		></textarea>
		<button type="button" onclick={addComment} data-testid="notes-comment-add">Add</button>
	</div>
</div>
