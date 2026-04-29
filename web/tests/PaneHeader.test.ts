import { describe, it, expect, vi, afterEach } from "vitest";
import { render, fireEvent, cleanup } from "@testing-library/svelte";
import PaneHeader from "$lib/components/prompts/PaneHeader.svelte";

afterEach(() => cleanup());

describe("PaneHeader", () => {
	it("renders a single-segment breadcrumb without a separator", () => {
		const onAction = vi.fn();
		const { getByTestId, container } = render(PaneHeader, {
			props: { crumbs: ["2 prompts"], actionLabel: "+ new prompt", onAction, testid: "h" },
		});
		expect(getByTestId("h").textContent).toContain("2 prompts");
		// PaneHeader is an alias of HeaderBar; the separator span carries
		// the .hb-sep class. None should render for a 1-element crumb path.
		expect(container.querySelector(".hb-sep")).toBeNull();
	});

	it("joins multi-segment crumbs with `›` separators", () => {
		const onAction = vi.fn();
		const { getByTestId, container } = render(PaneHeader, {
			props: {
				crumbs: ["basic-1", "v3 (head)"],
				actionLabel: "+ new run",
				onAction,
				testid: "h",
			},
		});
		const text = getByTestId("h").textContent ?? "";
		expect(text).toContain("basic-1");
		expect(text).toContain("v3 (head)");
		expect(container.querySelectorAll(".hb-sep").length).toBe(1);
	});

	it("clicking the action button fires onAction", async () => {
		const onAction = vi.fn();
		const { container } = render(PaneHeader, {
			props: {
				crumbs: ["basic-1"],
				actionLabel: "+ new version",
				onAction,
				actionTestid: "go",
			},
		});
		const btn = container.querySelector("[data-testid=go]") as HTMLButtonElement;
		await fireEvent.click(btn);
		expect(onAction).toHaveBeenCalledOnce();
	});

	it("omits the action button when no action is provided", () => {
		const { getByTestId, queryByRole } = render(PaneHeader, {
			props: { crumbs: ["no prompt", "0 versions"], testid: "h" },
		});
		expect(getByTestId("h").textContent).toContain("no prompt");
		expect(queryByRole("button")).toBeNull();
	});

});
