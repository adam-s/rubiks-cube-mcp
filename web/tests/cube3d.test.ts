import { describe, it, expect } from "vitest";
import {
	applyMove,
	parseMoveSeq,
	buildCubies,
	project,
	rotatePoint,
	cross2D,
	targetAngleFor,
	onLayer,
	stickerQuad,
	clampedAnimDurationMs,
	perMoveDurationMs,
	ANIM_DEFAULT_MS,
	ANIM_FLOOR_MS,
	ISOMETRIC_DEFAULTS,
	projectedBounds,
	type ProjectOpts,
} from "$lib/cube3d";
import { SOLVED } from "$lib/cube";

describe("cube3d.applyMove", () => {
	// Cross-check against the canonical Python applyMove
	// (packages/cube/src/cube/moves.py) via a fixture captured from a real
	// run JSONL. If this assertion ever fails, the perm tables here have
	// drifted from the server — fix HERE, not by patching the test.
	it("matches the server: D applied to a known scrambled facelet", () => {
		const pre = "FRRUUBDDBUUURRUFLDFFLBFDBFULLLDDBBBBDRRULDULDFFLFBLRRR";
		const post = "FRRUUBDDBUUURRUBFUFFLBFDULDBDLBDLBBLDRRULDRRRFFLFBLFLD";
		expect(applyMove(pre, "D")).toBe(post);
	});

	it("each base face is an involution under prime: M M' = I", () => {
		for (const m of ["U", "R", "F", "D", "L", "B"]) {
			const after = applyMove(applyMove(SOLVED, m), `${m}'`);
			expect(after).toBe(SOLVED);
		}
	});

	it("double moves are self-inverse: M2 M2 = I", () => {
		for (const m of ["U2", "R2", "F2", "D2", "L2", "B2"]) {
			expect(applyMove(applyMove(SOLVED, m), m)).toBe(SOLVED);
		}
	});

	it("U U U U = I (four CW quarter turns return to identity)", () => {
		let s = SOLVED;
		for (let i = 0; i < 4; i++) s = applyMove(s, "U");
		expect(s).toBe(SOLVED);
	});

	it("rejects unknown moves", () => {
		expect(() => applyMove(SOLVED, "X")).toThrow();
	});
});

describe("cube3d.parseMoveSeq", () => {
	it("splits a WCA-style sequence on whitespace", () => {
		expect(parseMoveSeq("R U R' U'")).toEqual(["R", "U", "R'", "U'"]);
	});
	it("ignores extra whitespace", () => {
		expect(parseMoveSeq("  R  U   ")).toEqual(["R", "U"]);
	});
	it("rejects unknown tokens", () => {
		expect(() => parseMoveSeq("R Q")).toThrow();
	});
});

describe("cube3d.buildCubies", () => {
	it("yields 26 cubies (3^3 minus center)", () => {
		expect(buildCubies(SOLVED)).toHaveLength(26);
	});
	it("solved cubies expose only matching face letters", () => {
		const cubies = buildCubies(SOLVED);
		for (const c of cubies) {
			for (const s of c.stickers) {
				expect(s.letter).toBe(s.dir);
			}
		}
	});
	it("corner cubies have 3 stickers, edges 2, centers 1", () => {
		const cubies = buildCubies(SOLVED);
		const counts = { 1: 0, 2: 0, 3: 0 } as Record<number, number>;
		for (const c of cubies) {
			counts[c.stickers.length] = (counts[c.stickers.length] ?? 0) + 1;
		}
		expect(counts[3]).toBe(8); // corners
		expect(counts[2]).toBe(12); // edges
		expect(counts[1]).toBe(6); // face centers
	});
});

describe("cube3d.project", () => {
	it("maps the cube centre to the origin", () => {
		const [x, y] = project([1.5, 1.5, 1.5]);
		expect(x).toBeCloseTo(0, 10);
		expect(y).toBeCloseTo(0, 10);
	});
	it("preserves left/right symmetry on the x-axis", () => {
		const [xL] = project([0, 1.5, 1.5]);
		const [xR] = project([3, 1.5, 1.5]);
		expect(xL).toBeCloseTo(-xR, 10);
	});
});

describe("cube3d.rotatePoint", () => {
	it("rotation by 0 is identity", () => {
		const p = rotatePoint([1, 2, 0.5], "z", 0);
		expect(p[0]).toBeCloseTo(1, 10);
		expect(p[1]).toBeCloseTo(2, 10);
		expect(p[2]).toBeCloseTo(0.5, 10);
	});
	it("rotation by 2π is (numerically) identity", () => {
		const p = rotatePoint([2, 1, 0], "x", 2 * Math.PI);
		expect(p[0]).toBeCloseTo(2, 8);
		expect(p[1]).toBeCloseTo(1, 8);
		expect(p[2]).toBeCloseTo(0, 8);
	});
});

describe("cube3d.targetAngleFor", () => {
	it("U is a quarter turn about +z (calibrated to URFDLB perm table)", () => {
		const t = targetAngleFor("U")!;
		expect(t.face).toBe("U");
		expect(t.axis).toBe("z");
		expect(t.angle).toBeCloseTo(Math.PI / 2, 10);
	});
	it("R2 is half a turn", () => {
		const t = targetAngleFor("R2")!;
		expect(Math.abs(t.angle)).toBeCloseTo(Math.PI, 10);
	});
	it("F' inverts F", () => {
		const f = targetAngleFor("F")!;
		const fp = targetAngleFor("F'")!;
		expect(fp.angle).toBeCloseTo(-f.angle, 10);
	});
});

describe("cube3d.onLayer", () => {
	it("a U-layer cubie is on the U layer but not the D layer", () => {
		expect(onLayer(0, 0, 2, "U")).toBe(true);
		expect(onLayer(0, 0, 2, "D")).toBe(false);
	});
});

describe("cube3d.stickerQuad", () => {
	it("returns 4 corners per sticker", () => {
		expect(stickerQuad(0, 0, 2, "U")).toHaveLength(4);
	});
});

describe("cube3d.cross2D", () => {
	it("CCW triangle has positive sign, CW has negative", () => {
		expect(cross2D([0, 0], [1, 0], [0, 1])).toBeGreaterThan(0);
		expect(cross2D([0, 0], [0, 1], [1, 0])).toBeLessThan(0);
	});
});

// ── Camera / parameterized projection ──────────────────────────────
describe("cube3d.project (parameterized)", () => {
	const SQRT2 = Math.SQRT2;
	const SQRT6 = Math.sqrt(6);

	it("ISOMETRIC_DEFAULTS reproduce the legacy academic-isometric formula", () => {
		// Test points that exercise each axis independently.
		const cases: Array<[[number, number, number], [number, number]]> = [
			[[0, 0, 0], [0, 0]],
			[[1, 0, 0], [1 / SQRT2, 1 / SQRT6]],
			[[0, 1, 0], [-1 / SQRT2, 1 / SQRT6]],
			[[0, 0, 1], [0, -2 / SQRT6]],
			[[3, 3, 3], [0, 0]], // diagonal projects to origin (degenerate)
			[[1.5, 1.5, 1.5], [0, 0]], // cube center
		];
		for (const [p, expected] of cases) {
			const actual = project(p);
			expect(actual[0]).toBeCloseTo(expected[0], 8);
			expect(actual[1]).toBeCloseTo(expected[1], 8);
		}
	});

	it("calling without opts is equivalent to calling with ISOMETRIC_DEFAULTS", () => {
		const a = project([1, 2, 3]);
		const b = project([1, 2, 3], ISOMETRIC_DEFAULTS);
		expect(a).toEqual(b);
	});

	it("yaw=0, pitch=0, perspective=false, no pivot is the trivial top-down projection", () => {
		// World x → screen_x, world z → screen_y (flipped because canvas y is down).
		// Y is depth; orthographic ignores it.
		const opts: ProjectOpts = { yaw: 0, pitch: 0, camDist: 1400, perspective: false };
		expect(project([5, 99, 0], opts)[0]).toBeCloseTo(5, 10);
		expect(project([0, 99, 5], opts)[1]).toBeCloseTo(-5, 10);
	});

	it("pivot translates rotation center", () => {
		// At any rotation, the pivot point itself should map to the world origin.
		const opts: ProjectOpts = { yaw: 1.2, pitch: 0.7, camDist: 1400, perspective: false, pivot: [3, 4, 5] };
		const [x, y] = project([3, 4, 5], opts);
		expect(x).toBeCloseTo(0, 10);
		expect(y).toBeCloseTo(0, 10);
	});

	it("perspective shrinks far points relative to near points", () => {
		// Same x at two different y depths. With pitch=0 yaw=0, depth = y.
		const baseOpts: ProjectOpts = { yaw: 0, pitch: 0, camDist: 100, perspective: true };
		const near = project([1, 0, 0], baseOpts);
		const far = project([1, 50, 0], baseOpts);
		expect(Math.abs(far[0])).toBeLessThan(Math.abs(near[0]));
	});

	it("orthographic ignores depth: same x produces same screen_x regardless of y", () => {
		const opts: ProjectOpts = { yaw: 0, pitch: 0, camDist: 100, perspective: false };
		const a = project([1, 0, 0], opts);
		const b = project([1, 50, 0], opts);
		expect(a[0]).toBeCloseTo(b[0], 10);
	});

	it("yaw rotates +x toward +y in the horizontal plane", () => {
		// Point at (1,0,0): with yaw=π/2, after rotation it should be at world-y=1 (depth)
		// and world-x=0. Orthographic projection drops depth, so screen_x ≈ 0.
		const opts: ProjectOpts = { yaw: Math.PI / 2, pitch: 0, camDist: 1400, perspective: false };
		const [x, y] = project([1, 0, 0], opts);
		expect(x).toBeCloseTo(0, 10);
		expect(y).toBeCloseTo(0, 10);
	});

	it("pitch alone tips +z toward camera (orthographic): +z stays on screen y-axis", () => {
		// pitch=π/2: +z rotates fully into the camera's forward direction.
		// Orthographic ignores depth, so a point at (0,0,1) projects to (0, 0).
		const opts: ProjectOpts = { yaw: 0, pitch: Math.PI / 2, camDist: 1400, perspective: false };
		const [x, y] = project([0, 0, 1], opts);
		expect(x).toBeCloseTo(0, 10);
		expect(y).toBeCloseTo(0, 10);
	});
});

describe("cube3d.projectedBounds", () => {
	it("at default isometric, the cube's screen bbox is centered on origin", () => {
		const b = projectedBounds();
		expect(b.minX).toBeCloseTo(-b.maxX, 8);
		expect(b.minY).toBeCloseTo(-b.maxY, 8);
	});

	it("returns finite bounds at any camera angle within a sensible range", () => {
		// Sweep a wide grid of yaw/pitch and ensure every result is finite.
		// Catches accidental introductions of NaN/Infinity in the projection.
		for (let y = -Math.PI; y < Math.PI; y += Math.PI / 4) {
			for (let p = -1.4; p <= 1.4; p += 0.4) {
				const opts: ProjectOpts = { yaw: y, pitch: p, camDist: 1400, perspective: false };
				const b = projectedBounds(opts);
				expect(Number.isFinite(b.minX)).toBe(true);
				expect(Number.isFinite(b.maxX)).toBe(true);
				expect(Number.isFinite(b.minY)).toBe(true);
				expect(Number.isFinite(b.maxY)).toBe(true);
				expect(b.maxX).toBeGreaterThan(b.minX);
				expect(b.maxY).toBeGreaterThan(b.minY);
			}
		}
	});

	it("rotating yaw by π brings the cube back to a mirrored bbox of equal size", () => {
		const a = projectedBounds({ yaw: 0.3, pitch: 0.2, camDist: 1400, perspective: false });
		const b = projectedBounds({ yaw: 0.3 + Math.PI, pitch: 0.2, camDist: 1400, perspective: false });
		expect(b.maxX - b.minX).toBeCloseTo(a.maxX - a.minX, 8);
		expect(b.maxY - b.minY).toBeCloseTo(a.maxY - a.minY, 8);
	});
});

// ── Animation duration policy ──────────────────────────────────────
// The policy maps (this_ts, next_ts, moveCount, playbackSpeed) to a
// tween duration with a floor and a ceiling, or signals "snap" when
// even the floor wouldn't fit. These tests pin the boundary behavior
// so the duration calc can't silently drift out of sync with the
// orchestrator's expectations in CubePanel.svelte.
describe("cube3d animation duration policy", () => {
	const NS_PER_MS = 1_000_000;
	function call(thisMs: number, nextMs: number | null, moveCount: number, speed: number) {
		return clampedAnimDurationMs({
			thisTs: thisMs * NS_PER_MS,
			nextTs: nextMs === null ? null : nextMs * NS_PER_MS,
			moveCount,
			playbackSpeed: speed,
		});
	}

	describe("perMoveDurationMs (uncapped)", () => {
		it("returns the default when there is no next tool_call", () => {
			expect(perMoveDurationMs({ thisTs: 0, nextTs: null, moveCount: 3, playbackSpeed: 1 })).toBe(ANIM_DEFAULT_MS);
		});
		it("scales by moveCount: 1000ms headroom / 5 moves = 180ms each", () => {
			// 1000 ms × 0.9 / 5 = 180
			const d = perMoveDurationMs({ thisTs: 0, nextTs: 1000 * NS_PER_MS, moveCount: 5, playbackSpeed: 1 });
			expect(d).toBeCloseTo(180, 6);
		});
		it("scales by playback speed: at 0.25× a 100ms gap feels like 400ms", () => {
			const d = perMoveDurationMs({ thisTs: 0, nextTs: 100 * NS_PER_MS, moveCount: 1, playbackSpeed: 0.25 });
			// 100 / 0.25 × 0.9 = 360
			expect(d).toBeCloseTo(360, 6);
		});
		it("treats playbackSpeed≤0 as 1× (defensive against paused playback)", () => {
			const a = perMoveDurationMs({ thisTs: 0, nextTs: 100 * NS_PER_MS, moveCount: 1, playbackSpeed: 0 });
			const b = perMoveDurationMs({ thisTs: 0, nextTs: 100 * NS_PER_MS, moveCount: 1, playbackSpeed: 1 });
			expect(a).toBe(b);
		});
	});

	describe("clampedAnimDurationMs", () => {
		it("caps at the default ceiling when there's plenty of headroom", () => {
			// 5 second gap, 1 move, 1× → 4500ms perMove → cap at 300
			expect(call(0, 5000, 1, 1)).toEqual({ durMs: ANIM_DEFAULT_MS, snap: false });
		});
		it("uses the headroom-scaled value in the middle band", () => {
			// 200ms gap, 1 move, 1× → 180ms perMove
			expect(call(0, 200, 1, 1)).toEqual({ durMs: 180, snap: false });
		});
		it("returns perMove (not snap) when just above the floor threshold", () => {
			// 67ms gap × 0.9 = 60.3 perMove, just above the 60ms floor.
			// Implementation: perMove ≥ floor → don't snap, use perMove
			// directly. (The Math.max(floor,…) clamp is a safety belt
			// that's already covered by the snap branch.)
			const result = call(0, 67, 1, 1);
			expect(result.snap).toBe(false);
			expect(result.durMs).toBeCloseTo(60.3, 6);
			expect(result.durMs).toBeGreaterThanOrEqual(ANIM_FLOOR_MS);
		});
		it("snaps when even the floor wouldn't fit", () => {
			// 30ms gap, 1 move, 1× → 27ms perMove < 60 floor → snap
			expect(call(0, 30, 1, 1)).toEqual({ durMs: 0, snap: true });
		});
		it("snaps when many moves are crammed into a small gap", () => {
			// 200ms gap, 10 moves → 18ms perMove → snap
			expect(call(0, 200, 10, 1)).toEqual({ durMs: 0, snap: true });
		});
		it("returns default when there's no next tool_call", () => {
			expect(call(0, null, 5, 1)).toEqual({ durMs: ANIM_DEFAULT_MS, snap: false });
		});
		it("at 4× rate, a 1s source-time gap feels like 250ms — caps at default", () => {
			// 1000ms / 4 × 0.9 / 1 = 225 → middle band, but specifically 225
			expect(call(0, 1000, 1, 4)).toEqual({ durMs: 225, snap: false });
		});
		it("real fake-provider density (sub-ms gap) snaps at every supported rate", () => {
			// fixture: events 1.5ms apart in source time
			for (const speed of [0.25, 0.5, 1, 2, 4]) {
				expect(call(0, 1.5, 1, speed).snap).toBe(true);
			}
		});
	});
});

// ── Geometry ↔ permutation consistency ─────────────────────────────
// The single most important invariant in this module: when CubeCanvas
// finishes a move animation (progress=1), the visible cube state must
// match what applyMove(facelet, move) produces. If the rotation sign
// or axis for any face disagrees with the URFDLB permutation table,
// the at-rest cube and the end-of-anim cube show different things —
// which is exactly the "impossible configurations" symptom we hit.
describe("cube3d geometry/perm consistency", () => {
	const FACES_NORMALS: Record<string, [number, number, number]> = {
		U: [0, 0, 1], D: [0, 0, -1],
		R: [1, 0, 0], L: [-1, 0, 0],
		F: [0, 1, 0], B: [0, -1, 0],
	};

	function rotateVec(v: [number, number, number], axis: "x" | "y" | "z", angle: number): [number, number, number] {
		const c = Math.cos(angle), s = Math.sin(angle);
		if (axis === "z") return [v[0] * c - v[1] * s, v[0] * s + v[1] * c, v[2]];
		if (axis === "x") return [v[0], v[1] * c - v[2] * s, v[1] * s + v[2] * c];
		return [v[0] * c + v[2] * s, v[1], -v[0] * s + v[2] * c];
	}

	function snapDir(n: [number, number, number]): "U" | "D" | "R" | "L" | "F" | "B" {
		const [x, y, z] = n.map((v) => Math.round(v));
		if (z === 1) return "U";
		if (z === -1) return "D";
		if (x === 1) return "R";
		if (x === -1) return "L";
		if (y === 1) return "F";
		return "B";
	}

	function encodeIdx(gx: number, gy: number, gz: number, dir: string): number {
		switch (dir) {
			case "U": return 0 + gy * 3 + gx;
			case "R": return 9 + (2 - gz) * 3 + (2 - gy);
			case "F": return 18 + (2 - gz) * 3 + gx;
			case "D": return 27 + (2 - gy) * 3 + gx;
			case "L": return 36 + (2 - gz) * 3 + gy;
			case "B": return 45 + (2 - gz) * 3 + (2 - gx);
		}
		throw new Error(`bad dir: ${dir}`);
	}

	// Render a facelet under a move at progress=1 *purely as a permutation*
	// (no canvas needed). For each cubie sticker, geometrically rotate its
	// position and normal under the move, then place its old letter at the
	// new face index in the output.
	function simulateRenderAtEnd(facelet: string, move: string): string {
		const target = targetAngleFor(move)!;
		const cubies = buildCubies(facelet);
		const out = new Array<string>(54);
		for (const cubie of cubies) {
			const rotating = onLayer(cubie.gx, cubie.gy, cubie.gz, target.face);
			const newCenter = rotating
				? rotatePoint([cubie.gx + 0.5, cubie.gy + 0.5, cubie.gz + 0.5], target.axis, target.angle)
				: [cubie.gx + 0.5, cubie.gy + 0.5, cubie.gz + 0.5] as [number, number, number];
			const ngx = Math.round(newCenter[0] - 0.5);
			const ngy = Math.round(newCenter[1] - 0.5);
			const ngz = Math.round(newCenter[2] - 0.5);
			for (const s of cubie.stickers) {
				const newNormal = rotating
					? rotateVec(FACES_NORMALS[s.dir], target.axis, target.angle)
					: FACES_NORMALS[s.dir];
				const newDir = snapDir(newNormal);
				out[encodeIdx(ngx, ngy, ngz, newDir)] = s.letter;
			}
		}
		return out.join("");
	}

	const ALL_MOVES = ["U", "U'", "U2", "R", "R'", "R2", "F", "F'", "F2", "D", "D'", "D2", "L", "L'", "L2", "B", "B'", "B2"];
	// Use a non-uniform pre-state so wrong permutations actually look
	// different. SOLVED would hide most sign errors.
	const SCRAMBLED = applyMove(applyMove(applyMove(applyMove(SOLVED, "R"), "U"), "F"), "L'");

	for (const m of ALL_MOVES) {
		it(`rotation at progress=1 of ${m} matches applyMove (solved pre-state)`, () => {
			expect(simulateRenderAtEnd(SOLVED, m)).toBe(applyMove(SOLVED, m));
		});
		it(`rotation at progress=1 of ${m} matches applyMove (scrambled pre-state)`, () => {
			expect(simulateRenderAtEnd(SCRAMBLED, m)).toBe(applyMove(SCRAMBLED, m));
		});
	}
});
