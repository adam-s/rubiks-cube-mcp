<script lang="ts">
	import { Dialog as DialogPrimitive } from "bits-ui";
	import { log, logErr } from "$lib/debug";
	import { onMount, onDestroy, tick } from "svelte";

	try { log("Dialog.wrapper.scriptTop", "script body entered", () => ({ hasWindow: typeof window, hasDocument: typeof document, hasGlobalThis: typeof globalThis })); } catch (e) { try { logErr("Dialog.wrapper.scriptTop", "log failed", e); } catch {} }
	try { log("Dialog.wrapper.bitsuiImport", "DialogPrimitive shape", () => ({ typeofDP: typeof DialogPrimitive, keys: DialogPrimitive ? Object.keys(DialogPrimitive as object) : null, hasRoot: typeof (DialogPrimitive as any)?.Root })); } catch (e) { try { logErr("Dialog.wrapper.bitsuiImport", "log failed", e); } catch {} }

	let {
		open = $bindable(false),
		children,
		...restProps
	}: DialogPrimitive.RootProps = $props();

	try { log("Dialog.wrapper.props", "props parsed", () => ({ open, hasChildren: typeof children, restKeys: Object.keys(restProps ?? {}), restPropsRaw: JSON.parse(JSON.stringify(restProps ?? {}, (_, v) => typeof v === "function" ? "[fn]" : v)) })); } catch (e) { try { logErr("Dialog.wrapper.props", "log failed", e); } catch {} }
	try { log("Dialog.wrapper.openInitial", "open initial value", () => ({ open, openType: typeof open })); } catch (e) { try { logErr("Dialog.wrapper.openInitial", "log failed", e); } catch {} }
	try { log("Dialog.wrapper.childrenInitial", "children initial", () => ({ childrenType: typeof children, childrenIsFn: typeof children === "function" })); } catch (e) { try { logErr("Dialog.wrapper.childrenInitial", "log failed", e); } catch {} }

	// Breadcrumb: confirm wrapper script runs in component scope before
	// bits-ui's Root mounts. If lifecycle_outside_component fires WITHOUT
	// this log preceding it, the wrapper itself isn't being treated as a
	// component (build pipeline regression).
	try { log("Dialog.wrapper.init", "mount", () => ({ open })); } catch (e) { try { logErr("Dialog.wrapper.init", "log failed", e); } catch {} }

	try {
		$effect.pre(() => {
			try { log("Dialog.wrapper.preEffect", "pre-effect ran", () => ({ open, restKeys: Object.keys(restProps ?? {}) })); } catch (e) { try { logErr("Dialog.wrapper.preEffect", "log failed", e); } catch {} }
		});
	} catch (e) { try { logErr("Dialog.wrapper.preEffect.setup", "failed", e); } catch {} }

	try {
		$effect(() => {
			try { log("Dialog.wrapper.effect", "effect ran", () => ({ open })); } catch (e) { try { logErr("Dialog.wrapper.effect", "log failed", e); } catch {} }
			return () => {
				try { log("Dialog.wrapper.effect.cleanup", "effect cleanup", () => ({ open })); } catch (e) { try { logErr("Dialog.wrapper.effect.cleanup", "log failed", e); } catch {} }
			};
		});
	} catch (e) { try { logErr("Dialog.wrapper.effect.setup", "failed", e); } catch {} }

	try {
		onMount(() => {
			try { log("Dialog.wrapper.onMount", "onMount fired", () => ({ open, hasDocument: typeof document })); } catch (e) { try { logErr("Dialog.wrapper.onMount", "log failed", e); } catch {} }
			return () => {
				try { log("Dialog.wrapper.onMount.cleanup", "onMount cleanup", () => ({})); } catch (e) { try { logErr("Dialog.wrapper.onMount.cleanup", "log failed", e); } catch {} }
			};
		});
	} catch (e) { try { logErr("Dialog.wrapper.onMount.setup", "failed", e); } catch {} }

	try {
		onDestroy(() => {
			try { log("Dialog.wrapper.onDestroy", "onDestroy fired", () => ({ open })); } catch (e) { try { logErr("Dialog.wrapper.onDestroy", "log failed", e); } catch {} }
		});
	} catch (e) { try { logErr("Dialog.wrapper.onDestroy.setup", "failed", e); } catch {} }

	try {
		tick().then(() => {
			try { log("Dialog.wrapper.tick", "post-mount tick", () => ({ open })); } catch (e) { try { logErr("Dialog.wrapper.tick", "log failed", e); } catch {} }
		}).catch((e) => { try { logErr("Dialog.wrapper.tick", "tick rejected", e); } catch {} });
	} catch (e) { try { logErr("Dialog.wrapper.tick.setup", "failed", e); } catch {} }

	function traceRender(loc: string, msg: string, data: () => Record<string, unknown>): string {
		try { log(loc, msg, data); } catch (e) { try { logErr(loc, "log failed", e); } catch {} }
		return "";
	}

	type ComponentFn = (anchor: unknown, props: Record<string, unknown>) => unknown;
	const RawDialogPrimitiveRoot = DialogPrimitive.Root as unknown as ComponentFn;
	const TracedDialogPrimitiveRoot = ((anchor: unknown, props: Record<string, unknown>) => {
		try { log("Dialog.wrapper.callPrimitiveRoot.before", "calling DialogPrimitive.Root", () => ({ open: props?.open, propKeys: Object.keys(props ?? {}) })); } catch (e) { try { logErr("Dialog.wrapper.callPrimitiveRoot.before", "log failed", e); } catch {} }
		try {
			const result = RawDialogPrimitiveRoot(anchor, props);
			try { log("Dialog.wrapper.callPrimitiveRoot.after", "DialogPrimitive.Root returned", () => ({ open: props?.open })); } catch (e) { try { logErr("Dialog.wrapper.callPrimitiveRoot.after", "log failed", e); } catch {} }
			return result;
		} catch (e) {
			try { logErr("Dialog.wrapper.callPrimitiveRoot.throw", "DialogPrimitive.Root threw", e); } catch {}
			throw e;
		}
	}) as unknown as typeof DialogPrimitive.Root;

	try { log("Dialog.wrapper.scriptEnd", "script body exited", () => ({ open })); } catch (e) { try { logErr("Dialog.wrapper.scriptEnd", "log failed", e); } catch {} }
</script>

{traceRender("Dialog.wrapper.beforePrimitiveRoot", "before DialogPrimitive.Root", () => ({ open, restKeys: Object.keys(restProps ?? {}), childrenType: typeof children }))}
<TracedDialogPrimitiveRoot bind:open {...restProps}>
	{@render children?.()}
</TracedDialogPrimitiveRoot>
{traceRender("Dialog.wrapper.afterPrimitiveRoot", "after DialogPrimitive.Root", () => ({ open }))}
