<script lang="ts">
	// Coach-prompts list. The divergent stats column for the coach kind
	// is "linked from N orchestrator agents" — that's what tells the
	// user whether a coach is actually in use, and surfaces the
	// 1-to-many cardinality (one coach prompt can drive multiple
	// orchestrator agents simultaneously).
	//
	// Per-row visuals come from .dash-list / .dash-list-row in app.css.
	// This component owns only the parent grid's column tracks (kind-
	// specific: a single `linked` cell + time).
	import type { CoachPromptListItem } from "$lib/api";
	import { ui } from "$lib/stores/ui.svelte";
	import { timeago } from "$lib/format";
	import { Pill } from "$lib/components/ui/pill";

	interface Props {
		prompts: CoachPromptListItem[];
		activeId: string | null;
	}
	let { prompts, activeId }: Props = $props();

	function pick(id: string) {
		ui.activePromptId = id;
		ui.focused = { kind: "prompt", id };
	}
</script>

<div class="pl" data-testid="coach-prompts-list">
	{#if prompts.length === 0}
		<p class="empty" data-testid="coach-prompts-empty">
			No coach prompts yet. Coaches are the system prompts that
			orchestrator agents use to rewrite a target prompt. Click
			<span class="empty-hl">"+ new coach"</span> to start from the
			default coaching template.
		</p>
	{:else}
		<ul class="dash-list">
			{#each prompts as p (p.id)}
				{@const active = activeId === p.id}
				<li
					class="dash-list-row"
					class:is-active={active}
					data-testid="prompt-list-row"
					data-prompt-id={p.id}
					data-active={active ? "true" : "false"}
				>
					<button
						type="button"
						class="dash-list-row-body"
						onclick={() => pick(p.id)}
						aria-pressed={active}
					>
						<span class="dash-list-rail" aria-hidden="true"></span>
						<span class="dash-list-line-1">
							<span class="dash-list-identity" data-testid="prompt-list-name-{p.id}">{p.name}</span>
							<Pill label={`v${p.version}`} />
						</span>
						<span class="dash-list-line-2">
							<span class="dash-list-cell tone-secondary">
								{p.linked_agent_count}
								{p.linked_agent_count === 1 ? "agent" : "agents"}
							</span>
							<span class="dash-list-time">{timeago(p.created_ns)}</span>
						</span>
					</button>
				</li>
			{/each}
		</ul>
	{/if}
</div>

<style>
	.pl {
		flex: 1 1 auto;
		display: flex;
		flex-direction: column;
		min-height: 0;
		overflow: hidden;
	}
	.empty {
		padding: 12px;
		color: var(--text-muted);
		font-size: 11px;
		line-height: 1.5;
	}
	.empty-hl {
		color: var(--accent);
		font-family: var(--font-mono);
		font-size: 10.5px;
	}
</style>
