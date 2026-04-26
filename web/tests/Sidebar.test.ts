import { describe, it, expect, afterEach } from "vitest";
import { render, fireEvent, cleanup } from "@testing-library/svelte";

afterEach(() => cleanup());

import RunRow from "$lib/components/sidebar/RunRow.svelte";
import FilterChips from "$lib/components/sidebar/FilterChips.svelte";
import { ui } from "$lib/stores/ui.svelte";

describe("Sidebar primitives", () => {
	it("clicking a RunRow sets ui.focused to that run", async () => {
		ui.focused = null;
		const run = {
			run_id: "run-1",
			workspace: "default",
			session_id: "sess-1",
			started_ns: Date.now() * 1e6,
			status: "solved",
			n_events: 12,
		};
		const { getByTestId } = render(RunRow, {
			props: { run, active: false, live: false },
		});
		await fireEvent.click(getByTestId("run-row"));
		expect(ui.focused).toEqual({
			kind: "run",
			id: "run-1",
			session_id: "sess-1",
			workspace: "default",
		});
	});

	it("toggling a status chip flips it on, then off", async () => {
		ui.clearSidebarFilters();
		const { getByTestId } = render(FilterChips);
		const chip = getByTestId("chip-status-solved");
		expect(chip.getAttribute("data-active")).toBe("false");
		await fireEvent.click(chip);
		expect(chip.getAttribute("data-active")).toBe("true");
		expect(ui.sidebarFilters.statuses.has("solved")).toBe(true);
		await fireEvent.click(chip);
		expect(ui.sidebarFilters.statuses.has("solved")).toBe(false);
	});
});
