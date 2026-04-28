import { describe, it, expect, afterEach } from "vitest";
import { render, cleanup } from "@testing-library/svelte";
import CubeCanvas from "$lib/components/cube/CubeCanvas.svelte";
import { SOLVED } from "$lib/cube";

afterEach(() => cleanup());

describe("CubeCanvas", () => {
	it("renders a canvas element with the expected test id", () => {
		const { getByTestId } = render(CubeCanvas, { props: { facelet: SOLVED } });
		const canvas = getByTestId("cube-canvas");
		expect(canvas.tagName.toLowerCase()).toBe("canvas");
	});

	// happy-dom does not implement Canvas2D; we only assert that mount with
	// optional props doesn't throw. Pixel-level rendering is verified via
	// Playwright (see e2e suite) where a real headless browser is available.
	it("accepts the full props surface without throwing", () => {
		expect(() =>
			render(CubeCanvas, {
				props: { facelet: SOLVED, move: "U", rotationProgress: 0.5 },
			}),
		).not.toThrow();
	});

	it("renders a canvas even with an invalid facelet (graceful degrade)", () => {
		const { getByTestId } = render(CubeCanvas, { props: { facelet: "BAD" } });
		expect(getByTestId("cube-canvas").tagName.toLowerCase()).toBe("canvas");
	});
});
