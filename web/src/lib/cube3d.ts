/**
 * Geometry + move algebra for the canvas Rubik's cube renderer.
 *
 * Two responsibilities:
 *   1. 3D→2D projection helpers used by CubeCanvas.svelte.
 *   2. A pure facelet→facelet `applyMove` so the animation orchestrator
 *      can compute intermediate states across a multi-move tool_call.
 *
 * Permutation tables are ported verbatim from
 * `packages/cube/src/cube/moves.py` — that file is the cross-language
 * source of truth for cube algebra in this repo. Any divergence is a
 * bug here, not there.
 *
 * Coordinate system (matches grpo/post/src/lib/rubiks/Cube.svelte):
 *   gx ∈ [0,3): 0 = L, 2 = R
 *   gy ∈ [0,3): 0 = B, 2 = F
 *   gz ∈ [0,3): 0 = D, 2 = U
 *
 * Face order in the facelet string is Kociemba's URFDLB (matches the
 * server, the dashboard, and CubeNet — *not* grpo's UDFBLR).
 */

export type V3 = [number, number, number];
export type V2 = [number, number];

export type FaceLetter = "U" | "R" | "F" | "D" | "L" | "B";
export type Axis = "x" | "y" | "z";

const FACES: FaceLetter[] = ["U", "R", "F", "D", "L", "B"];

// ── Move algebra ───────────────────────────────────────────────────

export type Move = string; // e.g. "U", "U'", "U2"

const _U_CYCLES: number[][] = [
	[0, 2, 8, 6],
	[1, 5, 7, 3],
	[18, 36, 45, 9],
	[19, 37, 46, 10],
	[20, 38, 47, 11],
];
const _D_CYCLES: number[][] = [
	[27, 29, 35, 33],
	[28, 32, 34, 30],
	[24, 15, 51, 42],
	[25, 16, 52, 43],
	[26, 17, 53, 44],
];
const _R_CYCLES: number[][] = [
	[9, 11, 17, 15],
	[10, 14, 16, 12],
	[8, 45, 35, 26],
	[5, 48, 32, 23],
	[2, 51, 29, 20],
];
const _L_CYCLES: number[][] = [
	[36, 38, 44, 42],
	[37, 41, 43, 39],
	[0, 18, 27, 53],
	[3, 21, 30, 50],
	[6, 24, 33, 47],
];
const _F_CYCLES: number[][] = [
	[18, 20, 26, 24],
	[19, 23, 25, 21],
	[6, 9, 29, 44],
	[7, 12, 28, 41],
	[8, 15, 27, 38],
];
const _B_CYCLES: number[][] = [
	[45, 47, 53, 51],
	[46, 50, 52, 48],
	[2, 36, 33, 17],
	[1, 39, 34, 14],
	[0, 42, 35, 11],
];

function cyclesToPerm(cycles: number[][]): number[] {
	const p = Array.from({ length: 54 }, (_, i) => i);
	for (const cyc of cycles) {
		const n = cyc.length;
		for (let i = 0; i < n; i++) {
			const src = cyc[i];
			const dst = cyc[(i + 1) % n];
			p[dst] = src;
		}
	}
	return p;
}

function invertPerm(p: number[]): number[] {
	const inv = new Array<number>(54);
	for (let i = 0; i < 54; i++) inv[p[i]] = i;
	return inv;
}

function composePerm(a: number[], b: number[]): number[] {
	const out = new Array<number>(54);
	for (let i = 0; i < 54; i++) out[i] = a[b[i]];
	return out;
}

const _BASE_PERMS: Record<FaceLetter, number[]> = {
	U: cyclesToPerm(_U_CYCLES),
	D: cyclesToPerm(_D_CYCLES),
	R: cyclesToPerm(_R_CYCLES),
	L: cyclesToPerm(_L_CYCLES),
	F: cyclesToPerm(_F_CYCLES),
	B: cyclesToPerm(_B_CYCLES),
};

const MOVE_PERMS: Record<string, number[]> = {};
for (const f of FACES) {
	const p = _BASE_PERMS[f];
	MOVE_PERMS[f] = p;
	MOVE_PERMS[f + "'"] = invertPerm(p);
	MOVE_PERMS[f + "2"] = composePerm(p, p);
}

export function applyMove(facelet: string, move: Move): string {
	const perm = MOVE_PERMS[move];
	if (!perm) throw new Error(`unknown move: ${move}`);
	const out = new Array<string>(54);
	for (let i = 0; i < 54; i++) out[i] = facelet[perm[i]];
	return out.join("");
}

export function parseMoveSeq(seq: string): Move[] {
	const out: Move[] = [];
	for (const tok of seq.trim().split(/\s+/)) {
		if (!tok) continue;
		if (!(tok in MOVE_PERMS)) throw new Error(`unknown move: ${tok}`);
		out.push(tok);
	}
	return out;
}

// ── 3D rotation about cube center ──────────────────────────────────

const N = 3;
const CENTER = N / 2;

export function rotatePoint(p: V3, axis: Axis, angle: number): V3 {
	const c = Math.cos(angle);
	const s = Math.sin(angle);
	if (axis === "z") {
		const dx = p[0] - CENTER;
		const dy = p[1] - CENTER;
		return [dx * c - dy * s + CENTER, dx * s + dy * c + CENTER, p[2]];
	}
	if (axis === "x") {
		const dy = p[1] - CENTER;
		const dz = p[2] - CENTER;
		return [p[0], dy * c - dz * s + CENTER, dy * s + dz * c + CENTER];
	}
	const dx = p[0] - CENTER;
	const dz = p[2] - CENTER;
	return [dx * c + dz * s + CENTER, p[1], -dx * s + dz * c + CENTER];
}

export function getRotation(face: FaceLetter): { axis: Axis; sign: number } {
	// Signs are calibrated to the URFDLB permutation table in
	// `packages/cube/src/cube/moves.py` (the cross-language source of
	// truth for cube algebra). U's cycle is F→L→B→R→F (CW from above),
	// which corresponds to a +π/2 rotation about +z under our axis
	// convention (+x=R, +y=F, +z=U). D is the inverse direction.
	//
	// Note: the grpo SVG reference uses the OPPOSITE direction for its
	// U/D cycle (F→R→B→L→F), so its `getRotation` had U sign=-1. Do not
	// copy grpo's signs without adjusting — they're calibrated to a
	// different perm table.
	switch (face) {
		case "U": return { axis: "z", sign: 1 };
		case "D": return { axis: "z", sign: -1 };
		case "R": return { axis: "x", sign: 1 };
		case "L": return { axis: "x", sign: -1 };
		case "F": return { axis: "y", sign: 1 };
		case "B": return { axis: "y", sign: -1 };
	}
}

export function targetAngleFor(move: Move): { face: FaceLetter; axis: Axis; angle: number } | null {
	const face = move[0] as FaceLetter;
	if (!FACES.includes(face)) return null;
	const isPrime = move.includes("'");
	const isDouble = move.includes("2");
	const rot = getRotation(face);
	const angle = (Math.PI / 2) * rot.sign * (isDouble ? 2 : 1) * (isPrime ? -1 : 1);
	return { face, axis: rot.axis, angle };
}

export function onLayer(gx: number, gy: number, gz: number, face: FaceLetter): boolean {
	switch (face) {
		case "U": return gz === N - 1;
		case "D": return gz === 0;
		case "R": return gx === N - 1;
		case "L": return gx === 0;
		case "F": return gy === N - 1;
		case "B": return gy === 0;
	}
}

// ── Sticker geometry ──────────────────────────────────────────────

export type FaceDir = FaceLetter;

const G = 0.04; // sticker inset; keeps a thin border between stickers

export function stickerQuad(gx: number, gy: number, gz: number, dir: FaceDir): V3[] {
	const g = G;
	switch (dir) {
		case "U":
			return [
				[gx + g, gy + g, N],
				[gx + 1 - g, gy + g, N],
				[gx + 1 - g, gy + 1 - g, N],
				[gx + g, gy + 1 - g, N],
			];
		case "D":
			return [
				[gx + g, gy + 1 - g, 0],
				[gx + 1 - g, gy + 1 - g, 0],
				[gx + 1 - g, gy + g, 0],
				[gx + g, gy + g, 0],
			];
		case "F":
			return [
				[gx + g, N, gz + g],
				[gx + g, N, gz + 1 - g],
				[gx + 1 - g, N, gz + 1 - g],
				[gx + 1 - g, N, gz + g],
			];
		case "B":
			return [
				[gx + 1 - g, 0, gz + g],
				[gx + 1 - g, 0, gz + 1 - g],
				[gx + g, 0, gz + 1 - g],
				[gx + g, 0, gz + g],
			];
		case "R":
			return [
				[N, gy + 1 - g, gz + g],
				[N, gy + 1 - g, gz + 1 - g],
				[N, gy + g, gz + 1 - g],
				[N, gy + g, gz + g],
			];
		case "L":
			return [
				[0, gy + g, gz + g],
				[0, gy + g, gz + 1 - g],
				[0, gy + 1 - g, gz + 1 - g],
				[0, gy + 1 - g, gz + g],
			];
	}
}

// ── Cubie construction from a URFDLB facelet ───────────────────────

export type Cubie = {
	gx: number;
	gy: number;
	gz: number;
	stickers: { dir: FaceDir; letter: FaceLetter }[];
};

function readSticker(facelet: string, gx: number, gy: number, gz: number, dir: FaceDir): FaceLetter {
	// Index formulas derived for face order URFDLB. See file header.
	let idx = 0;
	switch (dir) {
		case "U": idx = 0 + gy * 3 + gx; break;
		case "R": idx = 9 + (2 - gz) * 3 + (2 - gy); break;
		case "F": idx = 18 + (2 - gz) * 3 + gx; break;
		case "D": idx = 27 + (2 - gy) * 3 + gx; break;
		case "L": idx = 36 + (2 - gz) * 3 + gy; break;
		case "B": idx = 45 + (2 - gz) * 3 + (2 - gx); break;
	}
	return facelet[idx] as FaceLetter;
}

export function buildCubies(facelet: string): Cubie[] {
	const cubies: Cubie[] = [];
	for (let gx = 0; gx < N; gx++) {
		for (let gy = 0; gy < N; gy++) {
			for (let gz = 0; gz < N; gz++) {
				if (gx === 1 && gy === 1 && gz === 1) continue;
				const stickers: { dir: FaceDir; letter: FaceLetter }[] = [];
				if (gz === N - 1) stickers.push({ dir: "U", letter: readSticker(facelet, gx, gy, gz, "U") });
				if (gz === 0)     stickers.push({ dir: "D", letter: readSticker(facelet, gx, gy, gz, "D") });
				if (gy === N - 1) stickers.push({ dir: "F", letter: readSticker(facelet, gx, gy, gz, "F") });
				if (gy === 0)     stickers.push({ dir: "B", letter: readSticker(facelet, gx, gy, gz, "B") });
				if (gx === N - 1) stickers.push({ dir: "R", letter: readSticker(facelet, gx, gy, gz, "R") });
				if (gx === 0)     stickers.push({ dir: "L", letter: readSticker(facelet, gx, gy, gz, "L") });
				cubies.push({ gx, gy, gz, stickers });
			}
		}
	}
	return cubies;
}

// ── Camera + projection ────────────────────────────────────────────
// Yaw-then-pitch rotation followed by perspective division. Modeled
// directly after the working implementation in grpo's
// post/src/lib/components/viz/ModelDiagram.svelte (`projectXY`).
//
// Coord convention (matches our cube grid):
//   +x = right, +y = front (toward viewer at rest), +z = up
//
// Defaults reproduce the legacy academic-isometric formula
//   px = (x − y) / √2,  py = (x + y − 2z) / √6
// exactly. With perspective=false (the default), every yaw/pitch tuple
// is an orthographic projection — `camDist` only matters when the
// caller turns perspective on.

const SQRT3 = Math.sqrt(3);

export interface ProjectOpts {
	/** Rotation about +z (vertical axis) in radians. Positive = clockwise from above. */
	yaw: number;
	/** Rotation about +x (horizontal axis), applied AFTER yaw. */
	pitch: number;
	/** Camera distance in projection units. Larger = less perspective foreshortening. */
	camDist: number;
	/** When false, scale=1 (orthographic). When true, scale=camDist/(camDist+depth). */
	perspective: boolean;
	/** Optional rotation pivot. If omitted, rotation pivots about the world origin
	 *  (which keeps `project` value-equivalent to the legacy isometric formula). */
	pivot?: V3;
}

/** Defaults reproduce the previous academic-isometric formula exactly:
 *  yaw = +π/4, pitch = −arcsin(1/√3), perspective = false, no pivot. */
export const ISOMETRIC_DEFAULTS: ProjectOpts = {
	yaw: Math.PI / 4,
	pitch: -Math.asin(1 / SQRT3),
	camDist: 1400,
	perspective: false,
};

export function project(p: V3, opts: ProjectOpts = ISOMETRIC_DEFAULTS): V2 {
	const px = opts.pivot ? p[0] - opts.pivot[0] : p[0];
	const py = opts.pivot ? p[1] - opts.pivot[1] : p[1];
	const pz = opts.pivot ? p[2] - opts.pivot[2] : p[2];
	const cy = Math.cos(opts.yaw);
	const sy = Math.sin(opts.yaw);
	const cx = Math.cos(opts.pitch);
	const sx = Math.sin(opts.pitch);
	// Yaw about +z: rotates the horizontal plane.
	const x1 = px * cy - py * sy;
	const y1 = px * sy + py * cy;
	// Pitch about +x: tips the y/z plane.
	const y2 = y1 * cx - pz * sx;
	const z2 = y1 * sx + pz * cx;
	// Perspective division along camera-forward axis (y2 after rotation).
	const scale = opts.perspective ? opts.camDist / (opts.camDist + y2) : 1;
	// Canvas y points DOWN; world +z is UP, so flip the sign.
	return [x1 * scale, -z2 * scale];
}

export function cross2D(a: V2, b: V2, c: V2): number {
	return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
}

/** Screen-space AABB of the cube at a given camera. The 8 inflated-cube
 *  corners are projected and the min/max collected. Auto-fits at any
 *  camera angle without per-angle math.
 *
 *  The corners are taken at (-padding, N+padding) instead of (0, N) to
 *  leave a small visual buffer around the cube. Default padding=0.5
 *  reproduces the legacy `projectedExtents` formula (R = N + 0.5) so
 *  the at-rest cube renders at the same on-screen size as before.
 *
 *  Returns the AABB rather than width/height so the caller can also
 *  compute the centroid offset (for centering when min ≠ -max). */
export function projectedBounds(
	opts: ProjectOpts = ISOMETRIC_DEFAULTS,
	padding = 0.5,
): { minX: number; maxX: number; minY: number; maxY: number } {
	let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
	const lo = -padding;
	const hi = N + padding;
	for (let i = 0; i < 8; i++) {
		const c: V3 = [(i & 1) ? hi : lo, (i & 2) ? hi : lo, (i & 4) ? hi : lo];
		const [x, y] = project(c, opts);
		if (x < minX) minX = x;
		if (x > maxX) maxX = x;
		if (y < minY) minY = y;
		if (y > maxY) maxY = y;
	}
	return { minX, maxX, minY, maxY };
}

/** Backwards-compatible width/height accessor. Kept so existing callers
 *  continue to work; new code should use `projectedBounds` (which also
 *  exposes the centroid offset needed for off-axis cameras). */
export function projectedExtents(opts: ProjectOpts = ISOMETRIC_DEFAULTS): { width: number; height: number } {
	const b = projectedBounds(opts);
	return { width: b.maxX - b.minX, height: b.maxY - b.minY };
}

export const CUBE_N = N;

// ── Animation duration policy ──────────────────────────────────────
// CubePanel's animation orchestrator uses these to keep the cube
// synchronized to the playhead. Sparse events get the full default
// tween, dense events shrink toward the floor, and impossibly dense
// events skip the tween (snap=true). The policy is exposed as pure
// functions so the boundary behavior can be unit-tested.

export const ANIM_DEFAULT_MS = 300;
export const ANIM_FLOOR_MS = 60;
export const ANIM_HEADROOM_FRAC = 0.9;

export interface AnimDurationOpts {
	/** ts_ns of the tool_call we're about to animate. */
	thisTs: number;
	/** ts_ns of the *next* tool_call after this one, or null if none. */
	nextTs: number | null;
	/** Number of moves in this tool_call's sequence (≥1). */
	moveCount: number;
	/** ui.playbackSpeed, e.g. 0.25 / 0.5 / 1 / 2 / 4. 0 or negative is
	 *  treated as 1 (paused playback shouldn't crash the math). */
	playbackSpeed: number;
}

/** Per-move duration before clamping. May be Infinity (no next tool_call). */
export function perMoveDurationMs(opts: AnimDurationOpts): number {
	if (opts.nextTs === null) return ANIM_DEFAULT_MS;
	const speed = opts.playbackSpeed > 0 ? opts.playbackSpeed : 1;
	const headroomMs = ((opts.nextTs - opts.thisTs) / 1e6) / speed;
	return (headroomMs * ANIM_HEADROOM_FRAC) / Math.max(1, opts.moveCount);
}

/** Final tween duration policy. snap=true means skip the tween. */
export function clampedAnimDurationMs(opts: AnimDurationOpts): { durMs: number; snap: boolean } {
	const perMove = perMoveDurationMs(opts);
	if (perMove < ANIM_FLOOR_MS) return { durMs: 0, snap: true };
	return { durMs: Math.max(ANIM_FLOOR_MS, Math.min(ANIM_DEFAULT_MS, perMove)), snap: false };
}
