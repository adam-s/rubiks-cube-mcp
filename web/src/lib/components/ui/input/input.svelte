<script lang="ts">
	import type { HTMLInputAttributes, HTMLInputTypeAttribute } from "svelte/elements";
	import { cn, type WithElementRef } from "$lib/utils.js";

	type InputType = Exclude<HTMLInputTypeAttribute, "file">;

	type Props = WithElementRef<
		Omit<HTMLInputAttributes, "type"> &
			({ type: "file"; files?: FileList } | { type?: InputType; files?: undefined })
	>;

	let {
		ref = $bindable(null),
		value = $bindable(),
		type,
		files = $bindable(),
		class: className,
		"data-slot": dataSlot = "input",
		...restProps
	}: Props = $props();
</script>

{#if type === "file"}
	<input
		bind:this={ref}
		data-slot={dataSlot}
		class={cn(
			"bg-[var(--surface-subtle)] border-[var(--border-element)] focus-visible:border-[var(--accent)] focus-visible:ring-[var(--accent)]/40 aria-invalid:ring-destructive/20 dark:aria-invalid:ring-destructive/40 aria-invalid:border-destructive dark:aria-invalid:border-destructive/50 disabled:bg-[var(--surface-subtle)]/50 h-7 rounded-md border px-2 py-1 text-xs transition-colors file:h-5 file:text-xs file:font-medium focus-visible:ring-2 aria-invalid:ring-2 file:text-foreground placeholder:text-[var(--text-muted)] w-full min-w-0 outline-none file:inline-flex file:border-0 file:bg-transparent disabled:pointer-events-none disabled:cursor-not-allowed disabled:opacity-50",
			className
		)}
		type="file"
		bind:files
		bind:value
		{...restProps}
	/>
{:else}
	<input
		bind:this={ref}
		data-slot={dataSlot}
		class={cn(
			"bg-[var(--surface-subtle)] border-[var(--border-element)] focus-visible:border-[var(--accent)] focus-visible:ring-[var(--accent)]/40 aria-invalid:ring-destructive/20 dark:aria-invalid:ring-destructive/40 aria-invalid:border-destructive dark:aria-invalid:border-destructive/50 disabled:bg-[var(--surface-subtle)]/50 h-7 rounded-md border px-2 py-1 text-xs transition-colors file:h-5 file:text-xs file:font-medium focus-visible:ring-2 aria-invalid:ring-2 file:text-foreground placeholder:text-[var(--text-muted)] w-full min-w-0 outline-none file:inline-flex file:border-0 file:bg-transparent disabled:pointer-events-none disabled:cursor-not-allowed disabled:opacity-50",
			className
		)}
		{type}
		bind:value
		{...restProps}
	/>
{/if}
