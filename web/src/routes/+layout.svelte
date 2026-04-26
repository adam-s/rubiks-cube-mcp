<script lang="ts">
	import "../app.css";
	import { log } from "$lib/debug";

	let { children } = $props();

	log("Layout.init", "+layout.svelte script ran");
</script>

{@render children()}
