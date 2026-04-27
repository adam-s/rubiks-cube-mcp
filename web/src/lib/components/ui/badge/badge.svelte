<script lang="ts" module>
	import { type VariantProps, tv } from "tailwind-variants";

	// Square-cornered tag, not pill. Box-and-grid visual language matches
	// the filter chip swatch and timestrip thumbs (charter §10).
	export const badgeVariants = tv({
		base: "h-[18px] gap-1 rounded-md border border-transparent px-1.5 py-0 text-[10px] font-medium uppercase tracking-[0.04em] transition-colors has-data-[icon=inline-end]:pr-1 has-data-[icon=inline-start]:pl-1 [&>svg]:size-3! focus-visible:border-ring focus-visible:ring-ring/50 aria-invalid:ring-destructive/20 dark:aria-invalid:ring-destructive/40 aria-invalid:border-destructive group/badge inline-flex w-fit shrink-0 items-center justify-center overflow-hidden whitespace-nowrap focus-visible:ring-2 [&>svg]:pointer-events-none",
		variants: {
			variant: {
				default: "bg-[var(--surface-element)] text-[var(--text-primary)] [a]:hover:bg-[var(--surface-element-hover)]",
				secondary: "bg-transparent border-[var(--border-soft)] text-[var(--text-secondary)] [a]:hover:border-[var(--border-element)] [a]:hover:text-[var(--text-primary)]",
				destructive: "bg-transparent border-[var(--status-error)] text-[var(--status-error)]",
				outline: "border-[var(--border-soft)] text-[var(--text-secondary)] [a]:hover:border-[var(--border-element)]",
				ghost: "bg-transparent text-[var(--text-muted)] hover:bg-[var(--surface-element-hover)] hover:text-[var(--text-primary)]",
				link: "text-[var(--accent)] underline-offset-4 hover:underline",
			},
		},
		defaultVariants: {
			variant: "default",
		},
	});

	export type BadgeVariant = VariantProps<typeof badgeVariants>["variant"];
</script>

<script lang="ts">
	import type { HTMLAnchorAttributes } from "svelte/elements";
	import { cn, type WithElementRef } from "$lib/utils.js";

	let {
		ref = $bindable(null),
		href,
		class: className,
		variant = "default",
		children,
		...restProps
	}: WithElementRef<HTMLAnchorAttributes> & {
		variant?: BadgeVariant;
	} = $props();
</script>

<svelte:element
	this={href ? "a" : "span"}
	bind:this={ref}
	data-slot="badge"
	{href}
	class={cn(badgeVariants({ variant }), className)}
	{...restProps}
>
	{@render children?.()}
</svelte:element>
