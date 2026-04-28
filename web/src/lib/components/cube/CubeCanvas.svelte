<script lang="ts">
	/**
	 * Canvas-based pseudo-3D Rubik's cube renderer.
	 *
	 * Owns geometry only — no facelet mutation. The parent passes a
	 * pre-move facelet plus an optional `move + rotationProgress` to
	 * animate one face turn; at progress=1 the parent advances `facelet`
	 * to the post-move state and the next animation step starts. See
	 * CubePanel.svelte for the orchestrator.
	 *
	 * Camera: yaw + pitch + optional perspective. Drag-to-orbit on the
	 * canvas mutates yaw/pitch state; double-click resets. The pointer
	 * handler patterns are lifted from grpo's working ModelDiagram.svelte
	 * (setPointerCapture, dragStart snapshot, pitch clamp, etc.).
	 *
	 * Visibility: painter's algorithm by mean projected y, plus a 2D
	 * cross-product back-face cull. Three faces visible at any orbit angle.
	 *
	 * Sticker colors come from CSS custom properties (`--face-*`,
	 * `--face-stroke`).
	 */
	import {
		buildCubies,
		stickerQuad,
		project,
		rotatePoint,
		cross2D,
		targetAngleFor,
		onLayer,
		projectedBounds,
		ISOMETRIC_DEFAULTS,
		type Move,
		type FaceLetter,
		type V2,
		type ProjectOpts,
	} from "$lib/cube3d";

	interface Props {
		facelet: string;
		move?: Move | null;
		rotationProgress?: number;
		/** Override the camera defaults. Component still maintains its own
		 *  yaw/pitch state for orbiting; use this to seed initial values
		 *  or to expose perspective toggles from the parent. */
		camera?: Partial<ProjectOpts>;
		/** When false, drag/dblclick are no-ops. Hover stays free. */
		interactive?: boolean;
		/** Optional drag-handle element. When provided, the orbit/reset
		 *  handlers attach to it instead of the canvas — leaves the cube
		 *  surface free for other interactions (future sticker hits, etc.).
		 *  When null, falls back to the canvas itself. */
		handleEl?: HTMLElement | null;
		/** When true, draw a U/R/F/D/L/B label on each visible face's
		 *  center sticker so the user can identify faces at a glance even
		 *  when the cube is scrambled. */
		showLabels?: boolean;
	}
	let {
		facelet,
		move = null,
		rotationProgress = 0,
		camera,
		interactive = true,
		handleEl = null,
		showLabels = false,
	}: Props = $props();

	let canvasEl: HTMLCanvasElement | undefined = $state();
	let cssW = $state(0);
	let cssH = $state(0);

	type Palette = Record<FaceLetter, string> & { stroke: string };
	let palette: Palette | null = $state(null);

	// ── Camera ───────────────────────────────────────────────────────
	// Defaults reproduce the legacy isometric view exactly. `camera` prop
	// can override seeds; user drag mutates yaw/pitch directly.
	const initial: ProjectOpts = { ...ISOMETRIC_DEFAULTS, ...camera };
	let yaw = $state(initial.yaw);
	let pitch = $state(initial.pitch);
	let camDist = $state(initial.camDist);
	let perspective = $state(initial.perspective);

	// Pitch clamp prevents gimbal flip. Range chosen so the user can
	// orbit substantially in either direction from the isometric default
	// (~-0.615 rad) without lock-up.
	const PITCH_MIN = -1.4;
	const PITCH_MAX = 1.4;
	// Drag-pixel → radian sensitivity. 0.012 rad/px ≈ 260px for a full
	// 180° sweep — tuned for our cube panel (~520px wide), where the
	// grpo-calibrated 0.005 felt sluggish in interactive testing.
	const ORBIT_SENSITIVITY = 0.012;

	type DragSnapshot = { x: number; y: number; yaw: number; pitch: number };
	let isDragging = $state(false);
	let dragStart: DragSnapshot | null = null;

	function readPalette(): Palette {
		const styles = getComputedStyle(document.documentElement);
		const get = (name: string) => styles.getPropertyValue(name).trim() || "#888";
		return {
			U: get("--face-U"),
			R: get("--face-R"),
			F: get("--face-F"),
			D: get("--face-D"),
			L: get("--face-L"),
			B: get("--face-B"),
			stroke: get("--face-stroke"),
		};
	}

	$effect(() => {
		palette = readPalette();
	});

	$effect(() => {
		if (!canvasEl) return;
		const ro = new ResizeObserver((entries) => {
			for (const e of entries) {
				const r = e.contentRect;
				cssW = r.width;
				cssH = r.height;
			}
		});
		ro.observe(canvasEl);
		return () => ro.disconnect();
	});

	$effect(() => {
		// Re-render on any dependency change. Reading every dep up-front
		// ensures Svelte tracks them.
		void facelet; void move; void rotationProgress; void palette;
		void cssW; void cssH;
		void yaw; void pitch; void camDist; void perspective;
		void showLabels;
		draw();
	});

	function draw(): void {
		if (!canvasEl || !palette) return;
		if (cssW <= 0 || cssH <= 0) return;
		const ctx = canvasEl.getContext("2d");
		if (!ctx) return;

		const dpr = window.devicePixelRatio || 1;
		const pxW = Math.max(1, Math.round(cssW * dpr));
		const pxH = Math.max(1, Math.round(cssH * dpr));
		if (canvasEl.width !== pxW) canvasEl.width = pxW;
		if (canvasEl.height !== pxH) canvasEl.height = pxH;
		ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
		ctx.clearRect(0, 0, cssW, cssH);

		const opts: ProjectOpts = { yaw, pitch, camDist, perspective };
		// Fit-to-canvas based on the AT-REST bbox (isometric defaults),
		// not the live bbox at the current camera angle. Recomputing the
		// fit per-frame would cause the cube to "auto-zoom" as the user
		// orbits — at zero pitch the projected bbox is taller than wide,
		// at extreme pitch it's more square, and auto-fit would scale
		// each differently, amplifying the geometric foreshortening into
		// a confusing growing/shrinking effect. Fixing the scale to a
		// constant means individual faces still foreshorten (that's real
		// 3D), but the cube as a whole stays a consistent on-screen size.
		const restBounds = projectedBounds(); // uses ISOMETRIC_DEFAULTS
		const restW = restBounds.maxX - restBounds.minX;
		const restH = restBounds.maxY - restBounds.minY;
		const margin = 0.92;
		const scale = Math.min(cssW / restW, cssH / restH) * margin;
		// Center on the LIVE bbox centroid so off-axis cameras (where
		// the projected cube isn't symmetric about the origin) don't
		// drift to one corner. The scale stays fixed; only the offset moves.
		const live = projectedBounds(opts);
		const cx = cssW / 2 - ((live.minX + live.maxX) / 2) * scale;
		const cy = cssH / 2 - ((live.minY + live.maxY) / 2) * scale;

		const cubies = buildCubies(facelet);
		const target = move ? targetAngleFor(move) : null;
		const angle = target ? target.angle * rotationProgress : 0;

		type Poly = { screen: V2[]; fill: string; depth: number };
		const polys: Poly[] = [];

		for (const cubie of cubies) {
			const rotating = target ? onLayer(cubie.gx, cubie.gy, cubie.gz, target.face) : false;
			for (const sticker of cubie.stickers) {
				let corners = stickerQuad(cubie.gx, cubie.gy, cubie.gz, sticker.dir);
				if (rotating && target) {
					corners = corners.map((p) => rotatePoint(p, target.axis, angle));
				}
				const proj = corners.map((p) => project(p, opts));
				const screen: V2[] = proj.map((p) => [cx + p[0] * scale, cy + p[1] * scale]);

				const w = cross2D(screen[0], screen[1], screen[2]);
				if (w <= 0) continue;

				const depth = (proj[0][1] + proj[1][1] + proj[2][1] + proj[3][1]) / 4;
				polys.push({ screen, fill: palette[sticker.letter], depth });
			}
		}

		polys.sort((a, b) => b.depth - a.depth);

		ctx.lineWidth = 1.5;
		ctx.strokeStyle = palette.stroke;
		ctx.lineJoin = "round";
		for (const p of polys) {
			ctx.beginPath();
			ctx.moveTo(p.screen[0][0], p.screen[0][1]);
			ctx.lineTo(p.screen[1][0], p.screen[1][1]);
			ctx.lineTo(p.screen[2][0], p.screen[2][1]);
			ctx.lineTo(p.screen[3][0], p.screen[3][1]);
			ctx.closePath();
			ctx.fillStyle = p.fill;
			ctx.fill();
			ctx.stroke();
		}

		// Face labels (U/R/F/D/L/B) on each visible center sticker.
		// The 6 face centers are at fixed positions on the cube; we
		// project each, back-face cull via the same 2D winding test,
		// and draw text at the projected center if visible.
		if (showLabels) {
			const FACE_CUBIES: Record<FaceLetter, [number, number, number]> = {
				U: [1, 1, 2], D: [1, 1, 0],
				R: [2, 1, 1], L: [0, 1, 1],
				F: [1, 2, 1], B: [1, 0, 1],
			};
			const fontPx = Math.max(10, Math.round(scale * 0.45));
			ctx.fillStyle = palette.stroke;
			ctx.font = `600 ${fontPx}px var(--font-mono, ui-monospace, monospace)`;
			ctx.textAlign = "center";
			ctx.textBaseline = "middle";
			for (const face of Object.keys(FACE_CUBIES) as FaceLetter[]) {
				const [gx, gy, gz] = FACE_CUBIES[face];
				const corners = stickerQuad(gx, gy, gz, face);
				const proj = corners.map((p) => project(p, opts));
				const screen: V2[] = proj.map((p) => [cx + p[0] * scale, cy + p[1] * scale]);
				if (cross2D(screen[0], screen[1], screen[2]) <= 0) continue;
				const tx = (screen[0][0] + screen[1][0] + screen[2][0] + screen[3][0]) / 4;
				const ty = (screen[0][1] + screen[1][1] + screen[2][1] + screen[3][1]) / 4;
				ctx.fillText(face, tx, ty);
			}
		}
	}

	// ── Pointer handlers (lifted from grpo/post/.../ModelDiagram.svelte) ──
	// Attached to `handleEl` (if provided) or the canvas itself, via the
	// $effect below. Keeping client-coord-based deltas means the math is
	// agnostic to which element is the handle — could be a tiny gizmo
	// in the corner or the full canvas, same code.

	function onPointerDown(e: PointerEvent) {
		if (!interactive) return;
		if (e.button !== 0) return;
		const captureTarget = e.currentTarget as Element | null;
		isDragging = true;
		dragStart = { x: e.clientX, y: e.clientY, yaw, pitch };
		// Pointer capture keeps events flowing past the handle edge so
		// drag doesn't break when the cursor slips off it.
		if (captureTarget && "setPointerCapture" in captureTarget) {
			(captureTarget as Element & { setPointerCapture: (id: number) => void }).setPointerCapture(e.pointerId);
		}
		e.preventDefault();
	}

	function onPointerMove(e: PointerEvent) {
		if (!isDragging || !dragStart) return;
		const dx = e.clientX - dragStart.x;
		const dy = e.clientY - dragStart.y;
		// Snapshot deltas (not incremental) avoid drift accumulation.
		yaw = dragStart.yaw + dx * ORBIT_SENSITIVITY;
		pitch = Math.min(PITCH_MAX, Math.max(PITCH_MIN, dragStart.pitch + dy * ORBIT_SENSITIVITY));
	}

	function onPointerUp(e: PointerEvent) {
		if (!isDragging) return;
		isDragging = false;
		dragStart = null;
		const target = e.currentTarget as (Element & { hasPointerCapture?: (id: number) => boolean; releasePointerCapture?: (id: number) => void }) | null;
		if (target?.hasPointerCapture?.(e.pointerId)) target.releasePointerCapture?.(e.pointerId);
	}

	function onDoubleClick() {
		if (!interactive) return;
		yaw = initial.yaw;
		pitch = initial.pitch;
		camDist = initial.camDist;
		perspective = initial.perspective;
	}

	// Attach gesture handlers to whichever element is the drag handle —
	// the explicit `handleEl` prop wins, otherwise the canvas itself.
	$effect(() => {
		const el: HTMLElement | null = handleEl ?? canvasEl ?? null;
		if (!el) return;
		el.addEventListener("pointerdown", onPointerDown);
		el.addEventListener("pointermove", onPointerMove);
		el.addEventListener("pointerup", onPointerUp);
		el.addEventListener("pointercancel", onPointerUp);
		el.addEventListener("dblclick", onDoubleClick);
		return () => {
			el.removeEventListener("pointerdown", onPointerDown);
			el.removeEventListener("pointermove", onPointerMove);
			el.removeEventListener("pointerup", onPointerUp);
			el.removeEventListener("pointercancel", onPointerUp);
			el.removeEventListener("dblclick", onDoubleClick);
		};
	});
</script>

<canvas
	bind:this={canvasEl}
	data-testid="cube-canvas"
	class="rubiks-canvas"
	class:dragging={isDragging}
></canvas>

<style>
	.rubiks-canvas {
		display: block;
		width: 100%;
		height: 100%;
		touch-action: none;
	}
	/* Cursor hints live on whichever element is the drag handle (canvas
	   when `handleEl` is null, otherwise the parent's chosen handle). */
	.rubiks-canvas:not(.has-external-handle) {
		cursor: grab;
	}
	.rubiks-canvas.dragging {
		cursor: grabbing;
	}
</style>
