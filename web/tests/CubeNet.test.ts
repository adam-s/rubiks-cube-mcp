import { describe, it, expect, afterEach } from "vitest";
import { render, cleanup } from "@testing-library/svelte";

afterEach(() => cleanup());
import CubeNet from "$lib/components/cube/CubeNet.svelte";

const SOLVED =
	"UUUUUUUUU" + "RRRRRRRRR" + "FFFFFFFFF" + "DDDDDDDDD" + "LLLLLLLLL" + "BBBBBBBBB";

// CubeNet now reads sticker fills from the canonical face tokens in
// web/src/app.css (see web/docs/design/tokens.md §9). Concrete hex values
// live in app.css; the component just plumbs `var(--face-{LETTER})`.
const FACE_VAR: Record<string, string> = {
	U: "var(--face-u)",
	R: "var(--face-r)",
	F: "var(--face-f)",
	D: "var(--face-d)",
	L: "var(--face-l)",
	B: "var(--face-b)",
};

describe("CubeNet", () => {
	it("renders 54 stickers for a SOLVED facelet", () => {
		const { getAllByTestId } = render(CubeNet, { props: { facelet: SOLVED } });
		const stickers = getAllByTestId("cube-sticker");
		expect(stickers.length).toBe(54);
	});

	it("uses correct token per face", () => {
		const { getAllByTestId } = render(CubeNet, { props: { facelet: SOLVED } });
		const stickers = getAllByTestId("cube-sticker");
		const fills = stickers.map((s) => (s as unknown as SVGRectElement).style.fill || s.getAttribute("style") || "");
		const flat = fills.join(" ").toLowerCase();
		for (const v of Object.values(FACE_VAR)) {
			expect(flat).toContain(v);
		}
	});

	it("renders 0 stickers when facelet is invalid length", () => {
		const { queryAllByTestId } = render(CubeNet, { props: { facelet: "UUU" } });
		expect(queryAllByTestId("cube-sticker").length).toBe(0);
	});
});
