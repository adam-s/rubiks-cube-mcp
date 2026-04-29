<script lang="ts">
	// Tiny chip-style pill. Replaces ad-hoc inline definitions across
	// PromptList (.head), VersionList (.v-head), VersionDetail (.bm-head /
	// .bm-tag) — all four were the same 9.5px mono on surface-2 with a
	// 1px border-soft outline. Single primitive now.

	interface Props {
		label: string;
		// Reserved for the future. Today: only the neutral default.
		variant?: "default";
	}
	let { label, variant = "default" }: Props = $props();
</script>

<span class="pill" data-variant={variant}>{label}</span>

<style>
	.pill {
		flex: 0 0 auto;
		font-family: var(--font-mono);
		font-size: 9.5px;
		letter-spacing: 0.02em;
		color: var(--text-secondary);
		background: var(--surface-2);
		border: 1px solid var(--border-soft);
		border-radius: 3px;
		padding: 0 5px;
		line-height: 14px;
	}
</style>
