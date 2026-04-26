<!-- MIRROR: packages/dashboard/src/dashboard/viz.py -->
<!-- Layout and colors must match the Python renderer 1:1. -->
<script lang="ts">
	interface Props {
		facelet: string;
	}
	let { facelet }: Props = $props();

	// Sticker colors. Matches Python viz.py face palette.
	const FACE_COLORS: Record<string, string> = {
		U: "#ffffff",
		R: "#ff0000",
		F: "#00ff00",
		D: "#ffff00",
		L: "#ffa500",
		B: "#0000ff",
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
	const STROKE = "#222";
	const WIDTH = 12 * CELL;
	const HEIGHT = 9 * CELL;

	type Cell = { id: string; x: number; y: number; color: string };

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
					color: FACE_COLORS[letter] ?? "#888",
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
			stroke={STROKE}
			stroke-width="1"
			class="transition-[fill] duration-250"
			data-testid="cube-sticker"
			data-cell-id={cell.id}
		/>
	{/each}
</svg>
