import { describe, it, expect, afterEach } from "vitest";
import { render, cleanup } from "@testing-library/svelte";

afterEach(() => cleanup());
import CubeNet from "$lib/components/cube/CubeNet.svelte";

const SOLVED =
	"UUUUUUUUU" + "RRRRRRRRR" + "FFFFFFFFF" + "DDDDDDDDD" + "LLLLLLLLL" + "BBBBBBBBB";

const FACE_COLOR: Record<string, string> = {
	U: "#ffffff",
	R: "#ff0000",
	F: "#00ff00",
	D: "#ffff00",
	L: "#ffa500",
	B: "#0000ff",
};

describe("CubeNet", () => {
	it("renders 54 stickers for a SOLVED facelet", () => {
		const { getAllByTestId } = render(CubeNet, { props: { facelet: SOLVED } });
		const stickers = getAllByTestId("cube-sticker");
		expect(stickers.length).toBe(54);
	});

	it("uses correct color per face", () => {
		const { getAllByTestId } = render(CubeNet, { props: { facelet: SOLVED } });
		const stickers = getAllByTestId("cube-sticker");
		// Order in CubeNet iterates U,L,F,R,B,D — center stickers (index 4 of each group of 9)
		// Just check that fills appear for each face's color.
		const fills = stickers.map((s) => (s as unknown as SVGRectElement).style.fill || s.getAttribute("style") || "");
		const flat = fills.join(" ");
		for (const c of Object.values(FACE_COLOR)) {
			expect(flat.toLowerCase()).toContain(c.toLowerCase());
		}
	});

	it("renders 0 stickers when facelet is invalid length", () => {
		const { queryAllByTestId } = render(CubeNet, { props: { facelet: "UUU" } });
		expect(queryAllByTestId("cube-sticker").length).toBe(0);
	});
});
