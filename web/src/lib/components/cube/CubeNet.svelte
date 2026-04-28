<!-- MIRROR: packages/dashboard/src/dashboard/viz.py -->
<!-- Layout and colors must match the Python renderer 1:1. -->
<script lang="ts">
	interface Props {
		facelet: string;
		/** When true, draw the face letter (U/R/F/D/L/B) on each face's
		 *  center sticker so faces can be identified at a glance. */
		showLabels?: boolean;
	}
	let { facelet, showLabels = false }: Props = $props();

	// Sticker colors are tokens — see web/src/app.css `--face-U…--face-B`.
	// The CSS-var indirection means the palette can be retuned without
	// touching component code; Python viz.py keeps an independent copy and
	// remains the cross-language source of truth for the hex values.
	const FACE_VARS: Record<string, string> = {
		U: "var(--face-U)",
		R: "var(--face-R)",
		F: "var(--face-F)",
		D: "var(--face-D)",
		L: "var(--face-L)",
		B: "var(--face-B)",
	};

	// Layout: U on top; L F R B middle; D below F.
	const FACE_POS: Record<string, [number, number]> = {
		U: [3, 0],
		L: [0, 3],
		F: [3, 3],
		R: [6, 3],
		B: [9, 3],
		D: [3, 6],
	};

	const FACE_ORDER = "URFDLB";
	const CELL = 28;
	const WIDTH = 12 * CELL;
	const HEIGHT = 9 * CELL;

	type Cell = { id: string; x: number; y: number; color: string };

	interface FaceLabel { letter: string; cx: number; cy: number }
	function buildLabels(): FaceLabel[] {
		const out: FaceLabel[] = [];
		for (const f of FACE_ORDER) {
			const pos = FACE_POS[f];
			if (!pos) continue;
			out.push({
				letter: f,
				cx: (pos[0] + 1.5) * CELL,
				cy: (pos[1] + 1.5) * CELL,
			});
		}
		return out;
	}
	const labels: FaceLabel[] = buildLabels();

	const cells = $derived.by<Cell[]>(() => {
		const out: Cell[] = [];
		if (!facelet || facelet.length !== 54) return out;
		for (const face of Object.keys(FACE_POS)) {
			const [fc, fr] = FACE_POS[face];
			const base = FACE_ORDER.indexOf(face) * 9;
			for (let i = 0; i < 9; i++) {
				const r = Math.floor(i / 3);
				const c = i % 3;
				const letter = facelet[base + i];
				out.push({
					id: `${face}-${i}`,
					x: (fc + c) * CELL,
					y: (fr + r) * CELL,
					color: FACE_VARS[letter] ?? "var(--text-muted)",
				});
			}
		}
		return out;
	});
</script>

<svg
	xmlns="http://www.w3.org/2000/svg"
	viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
	data-testid="cube-net"
	preserveAspectRatio="xMidYMid meet"
	class="max-w-full h-auto"
>
	<rect width="100%" height="100%" fill="transparent" />
	{#each cells as cell (cell.id)}
		<rect
			x={cell.x}
			y={cell.y}
			width={CELL}
			height={CELL}
			style:fill={cell.color}
			style:stroke="var(--face-stroke)"
			stroke-width="1"
			class="transition-[fill] duration-250"
			data-testid="cube-sticker"
			data-cell-id={cell.id}
		/>
	{/each}
	{#if showLabels}
		{#each labels as l (l.letter)}
			<text
				x={l.cx}
				y={l.cy}
				text-anchor="middle"
				dominant-baseline="middle"
				font-family="var(--font-mono, ui-monospace, monospace)"
				font-size={CELL * 0.55}
				font-weight="600"
				fill="var(--face-stroke)"
				data-testid="cube-face-label"
				style="pointer-events:none; user-select:none;"
			>{l.letter}</text>
		{/each}
	{/if}
</svg>
