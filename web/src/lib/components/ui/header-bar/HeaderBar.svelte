<script lang="ts">
	// Single primitive for every pane / panel header strip in the app.
	// One component, one visual rhythm:
	//   • height           = var(--pane-header)        // 28px
	//   • bg               = var(--surface-2)
	//   • underline        = 1px var(--border-soft)
	//   • typography       = mono 11px lowercase, var(--text-secondary)
	// Replaces the previous siblings: PaneHeader (.ph), PromptSearchBar
	// (.psb), CubePanel viewport-bar (.viewport-bar), Inspector (.th).
	//
	// Left side: pass either `crumbs` (breadcrumb path joined by ›) OR
	// `label` (single-token primary), not both.
	// Right side: pass either `actionLabel` + `onAction` for a ghost
	// button, OR `trailing` for a static/status text. Mutually exclusive
	// at the call site; if both arrive, `action` wins.
	//
	// `trailingTone` colors the trailing text without leaking raw hex into
	// component code: "muted" (default) | "secondary" | "ok" | "error".

	type Tone = "muted" | "secondary" | "ok" | "error" | "warn" | "live" | "cancel";
	interface Props {
		crumbs?: string[];
		label?: string;
		actionLabel?: string;
		onAction?: () => void;
		trailing?: string;
		trailingTone?: Tone;
		testid?: string;
		actionTestid?: string;
		trailingTestid?: string;
		labelTestid?: string;
	}
	let {
		crumbs,
		label,
		actionLabel,
		onAction,
		trailing,
		trailingTone = "muted",
		testid,
		actionTestid,
		trailingTestid,
		labelTestid,
	}: Props = $props();

	// Pre-flatten crumbs into [{kind:"crumb"|"sep", text}] so the template's
	// #each has a single homogeneous list. The conditional-separator-inside-
	// each pattern triggers a happy-dom Svelte-5 quirk during testing-library
	// teardown (`__t` null on text-node tracker); flattening sidesteps it.
	const items = $derived.by<{ kind: "crumb" | "sep"; text: string; key: string }[]>(() => {
		const out: { kind: "crumb" | "sep"; text: string; key: string }[] = [];
		(crumbs ?? []).forEach((c, i) => {
			if (i > 0) out.push({ kind: "sep", text: "›", key: `s${i}` });
			out.push({ kind: "crumb", text: c, key: `c${i}` });
		});
		return out;
	});
</script>

<div class="hb" data-testid={testid || undefined}>
	<div class="hb-left">
		{#if crumbs && crumbs.length > 0}
			{#each items as it (it.key)}
				{#if it.kind === "sep"}
					<span class="hb-sep">{it.text}</span>
				{:else}
					<span class="hb-crumb truncate">{it.text}</span>
				{/if}
			{/each}
		{:else if label}
			<span class="hb-label truncate" data-testid={labelTestid || undefined}>{label}</span>
		{/if}
	</div>
	{#if actionLabel && onAction}
		<button
			type="button"
			class="dash-pane-action"
			onclick={onAction}
			data-testid={actionTestid || undefined}
		>{actionLabel}</button>
	{:else if trailing}
		<span
			class="hb-trailing truncate"
			data-tone={trailingTone}
			data-testid={trailingTestid || undefined}
		>{trailing}</span>
	{/if}
</div>

<style>
	.hb {
		flex: 0 0 auto;
		display: flex;
		align-items: center;
		gap: 8px;
		height: var(--pane-header);
		padding: 0 8px;
		font-family: var(--font-mono);
		font-size: 11px;
		color: var(--text-secondary);
		border-bottom: 1px solid var(--border-soft);
		background: var(--surface-2);
		min-width: 0;
	}
	.hb-left {
		display: flex;
		align-items: center;
		gap: 6px;
		flex: 1 1 auto;
		min-width: 0;
	}
	.hb-crumb { color: var(--text-secondary); font-weight: 500; }
	.hb-sep { color: var(--text-muted); }
	.hb-label { color: var(--text-secondary); font-weight: 500; text-transform: lowercase; }
	.hb-trailing { font-family: var(--font-mono); font-size: 11px; letter-spacing: 0.04em; text-transform: lowercase; }
	.hb-trailing[data-tone="muted"] { color: var(--text-muted); }
	.hb-trailing[data-tone="secondary"] { color: var(--text-secondary); }
	.hb-trailing[data-tone="ok"] { color: var(--status-ok); }
	.hb-trailing[data-tone="error"] { color: var(--status-error); }
	.hb-trailing[data-tone="warn"] { color: var(--status-warn); }
	.hb-trailing[data-tone="live"] { color: var(--status-live); }
	.hb-trailing[data-tone="cancel"] { color: var(--status-cancel); }
	.truncate { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
</style>
