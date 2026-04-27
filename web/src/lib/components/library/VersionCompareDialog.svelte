<script lang="ts">
	import * as Dialog from "$lib/components/ui/dialog";
	import { Button } from "$lib/components/ui/button";
	import type { PromptVersion, RecentRun } from "$lib/api";
	import { lineDiff } from "$lib/diff/lineDiff";
	import { ui } from "$lib/stores/ui.svelte";
	import { timeago } from "$lib/format";

	interface Props {
		open: boolean;
		setOpen: (v: boolean) => void;
		left: PromptVersion;
		right: PromptVersion;
		runs: RecentRun[];
	}
	let { open = $bindable(), setOpen, left, right, runs }: Props = $props();

	type SortCol = "started" | "version" | "status" | "turns" | "cost";
	let sortCol = $state<SortCol>("started");
	let sortDir = $state<"asc" | "desc">("desc");

	const ops = $derived(lineDiff(left.body, right.body));

	function statsFor(versionId: string) {
		const filtered = runs.filter((r) => {
			const m = r.meta;
			return typeof m?.prompt_version_id === "string" && m.prompt_version_id === versionId;
		});
		const n = filtered.length;
		const solved = filtered.filter((r) => r.status === "solved").length;
		let costSum = 0;
		let turnsSum = 0;
		let costN = 0;
		let turnsN = 0;
		for (const r of filtered) {
			const m = r.meta ?? {};
			if (typeof m.cost_usd === "number") { costSum += m.cost_usd; costN++; }
			if (typeof m.n_turns === "number") { turnsSum += m.n_turns; turnsN++; }
		}
		return {
			runs: filtered,
			n,
			solved,
			pctSolved: n === 0 ? 0 : Math.round((solved / n) * 100),
			totalCost: costSum,
			avgCost: costN === 0 ? 0 : costSum / costN,
			avgTurns: turnsN === 0 ? 0 : turnsSum / turnsN,
		};
	}

	const leftStats = $derived(statsFor(left.id));
	const rightStats = $derived(statsFor(right.id));

	type Row = { run_id: string; session_id: string; workspace: string; version: number; status: string; turns: number | null; cost: number | null; started_ns: number | null };
	const allRows = $derived.by<Row[]>(() => {
		const out: Row[] = [];
		for (const stats of [leftStats, rightStats]) {
			for (const r of stats.runs) {
				const m = r.meta ?? {};
				const v = stats === leftStats ? left.version : right.version;
				out.push({
					run_id: r.run_id,
					session_id: r.session_id,
					workspace: r.workspace,
					version: v,
					status: r.status,
					turns: typeof m.n_turns === "number" ? m.n_turns : null,
					cost: typeof m.cost_usd === "number" ? m.cost_usd : null,
					started_ns: r.started_ns,
				});
			}
		}
		return out;
	});

	const sortedRows = $derived.by(() => {
		const rows = [...allRows];
		const dir = sortDir === "asc" ? 1 : -1;
		rows.sort((a, b) => {
			const va = (a as unknown as Record<string, unknown>)[sortCol === "started" ? "started_ns" : sortCol];
			const vb = (b as unknown as Record<string, unknown>)[sortCol === "started" ? "started_ns" : sortCol];
			if (va == null && vb == null) return 0;
			if (va == null) return 1;
			if (vb == null) return -1;
			if (typeof va === "number" && typeof vb === "number") return (va - vb) * dir;
			return String(va).localeCompare(String(vb)) * dir;
		});
		return rows;
	});

	function setSort(c: SortCol) {
		if (sortCol === c) sortDir = sortDir === "asc" ? "desc" : "asc";
		else { sortCol = c; sortDir = c === "started" ? "desc" : "asc"; }
	}

	function focusRun(row: Row) {
		ui.focused = { kind: "run", id: row.run_id, session_id: row.session_id, workspace: row.workspace };
		setOpen(false);
	}

	function fmtMoney(v: number): string {
		if (v === 0) return "$0";
		if (v < 0.01) return `$${v.toFixed(4)}`;
		return `$${v.toFixed(3)}`;
	}
</script>

<Dialog.Root bind:open>
	<Dialog.Content class="max-w-3xl" data-testid="version-compare-dialog">
		<Dialog.Header>
			<Dialog.Title>Compare: v{left.version} vs v{right.version}</Dialog.Title>
		</Dialog.Header>

		<div class="grid gap-3 text-xs">
			<div>
				<div class="text-muted-foreground mb-1 uppercase tracking-wide">Body diff</div>
				<pre class="border-border bg-background max-h-72 overflow-auto rounded-md border p-2 font-mono text-[11px] leading-snug" data-testid="version-compare-diff">{#each ops as op, i (i)}{#if op.kind === "eq"}<span class="text-muted-foreground">{"  " + op.text}
</span>{:else if op.kind === "del"}<span class="text-destructive">{"- " + op.text}
</span>{:else}<span class="text-emerald-600 dark:text-emerald-400">{"+ " + op.text}
</span>{/if}{/each}</pre>
			</div>

			<div class="grid grid-cols-2 gap-3" data-testid="version-compare-aggregates">
				{#each [{ v: left, s: leftStats }, { v: right, s: rightStats }] as col (col.v.id)}
					<div class="border-border rounded-md border p-2">
						<div class="text-muted-foreground mb-1 font-mono">v{col.v.version} · {timeago(col.v.created_ns)}</div>
						<div class="grid grid-cols-2 gap-x-3 gap-y-0.5 font-mono">
							<span class="text-muted-foreground">runs</span><span>{col.s.n}</span>
							<span class="text-muted-foreground">solved</span><span>{col.s.pctSolved}%</span>
							<span class="text-muted-foreground">total</span><span>{fmtMoney(col.s.totalCost)}</span>
							<span class="text-muted-foreground">avg cost</span><span>{fmtMoney(col.s.avgCost)}</span>
							<span class="text-muted-foreground">avg turns</span><span>{col.s.avgTurns ? col.s.avgTurns.toFixed(1) : "—"}</span>
						</div>
					</div>
				{/each}
			</div>

			<div>
				<div class="text-muted-foreground mb-1 uppercase tracking-wide">Run-by-run ({sortedRows.length})</div>
				{#if sortedRows.length === 0}
					<div class="text-muted-foreground font-mono">no runs</div>
				{:else}
					<div class="border-border max-h-56 overflow-auto rounded-md border" data-testid="version-compare-runs">
						<table class="w-full font-mono text-[11px]">
							<thead class="bg-muted text-muted-foreground sticky top-0">
								<tr>
									<th class="cursor-pointer px-2 py-1 text-left" onclick={() => setSort("started")} data-testid="vc-sort-started">started{sortCol === "started" ? (sortDir === "asc" ? " ↑" : " ↓") : ""}</th>
									<th class="cursor-pointer px-2 py-1 text-left" onclick={() => setSort("version")} data-testid="vc-sort-version">v{sortCol === "version" ? (sortDir === "asc" ? " ↑" : " ↓") : ""}</th>
									<th class="cursor-pointer px-2 py-1 text-left" onclick={() => setSort("status")} data-testid="vc-sort-status">status{sortCol === "status" ? (sortDir === "asc" ? " ↑" : " ↓") : ""}</th>
									<th class="cursor-pointer px-2 py-1 text-right" onclick={() => setSort("turns")} data-testid="vc-sort-turns">turns{sortCol === "turns" ? (sortDir === "asc" ? " ↑" : " ↓") : ""}</th>
									<th class="cursor-pointer px-2 py-1 text-right" onclick={() => setSort("cost")} data-testid="vc-sort-cost">cost{sortCol === "cost" ? (sortDir === "asc" ? " ↑" : " ↓") : ""}</th>
								</tr>
							</thead>
							<tbody>
								{#each sortedRows as row (row.run_id)}
									<tr class="hover:bg-muted/50 cursor-pointer" onclick={() => focusRun(row)} data-testid="vc-row" data-run-id={row.run_id}>
										<td class="text-muted-foreground px-2 py-0.5">{row.started_ns ? timeago(row.started_ns) : "—"}</td>
										<td class="px-2 py-0.5">v{row.version}</td>
										<td class="px-2 py-0.5">{row.status}</td>
										<td class="px-2 py-0.5 text-right">{row.turns ?? "—"}</td>
										<td class="px-2 py-0.5 text-right">{row.cost == null ? "—" : fmtMoney(row.cost)}</td>
									</tr>
								{/each}
							</tbody>
						</table>
					</div>
				{/if}
			</div>
		</div>

		<Dialog.Footer>
			<Button variant="outline" onclick={() => setOpen(false)}>Close</Button>
		</Dialog.Footer>
	</Dialog.Content>
</Dialog.Root>
