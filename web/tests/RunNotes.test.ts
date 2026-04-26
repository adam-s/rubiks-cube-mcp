import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, fireEvent, cleanup, waitFor } from "@testing-library/svelte";

import RunNotes from "$lib/components/inspector/RunNotes.svelte";

const EMPTY = {
	run_id: "run-1",
	label: "",
	tags: [],
	score: null,
	comments: [],
	updated_ns: 0,
};

let putBodies: unknown[] = [];

beforeEach(() => {
	putBodies = [];
	vi.stubGlobal(
		"fetch",
		vi.fn(async (url: string, init?: RequestInit) => {
			if (init?.method === "PUT") {
				putBodies.push(JSON.parse(init.body as string));
				return { ok: true, json: async () => ({ ...EMPTY, ...JSON.parse(init.body as string) }) } as unknown as Response;
			}
			return { ok: true, json: async () => EMPTY } as unknown as Response;
		}),
	);
});

afterEach(() => {
	cleanup();
	vi.unstubAllGlobals();
});

describe("RunNotes", () => {
	it("typing a label and blurring PUTs notes payload", async () => {
		const { findByTestId } = render(RunNotes, { props: { run_id: "run-1" } });
		const input = (await findByTestId("notes-label")) as HTMLInputElement;
		// Wait for the initial GET to settle so the component knows notes is non-null.
		await waitFor(() => expect((globalThis.fetch as unknown as { mock: { calls: unknown[][] } }).mock.calls.length).toBeGreaterThan(0));
		await new Promise((r) => setTimeout(r, 10));
		await fireEvent.input(input, { target: { value: "hello" } });
		await fireEvent.blur(input);
		await waitFor(() => expect(putBodies.length).toBeGreaterThan(0));
		expect((putBodies[0] as { label: string }).label).toBe("hello");
	});
});
