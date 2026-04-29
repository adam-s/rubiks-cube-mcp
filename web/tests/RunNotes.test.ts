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
	it("treats GET 404 as empty notes (no raw error surfaced)", async () => {
		vi.unstubAllGlobals();
		vi.stubGlobal(
			"fetch",
			vi.fn(async (_url: string, init?: RequestInit) => {
				if (init?.method === "PUT") {
					return { ok: true, json: async () => EMPTY } as unknown as Response;
				}
				return {
					ok: false,
					status: 404,
					text: async () => "not found",
				} as unknown as Response;
			}),
		);
		const { findByTestId, container } = render(RunNotes, {
			props: { run_id: "run-1", workspace: "default", session_id: "s1" },
		});
		const input = (await findByTestId("notes-label")) as HTMLInputElement;
		// Allow the GET to settle.
		await waitFor(() =>
			expect((globalThis.fetch as unknown as { mock: { calls: unknown[][] } }).mock.calls.length).toBeGreaterThan(0),
		);
		await new Promise((r) => setTimeout(r, 10));
		// No error row rendered.
		expect(container.querySelector(".err")).toBeNull();
		// Editing now persists via PUT (notes treated as empty).
		await fireEvent.input(input, { target: { value: "fresh" } });
		await fireEvent.blur(input);
		// PUT should succeed without a raw HTTP error appearing.
		expect(container.querySelector(".err")).toBeNull();
	});

	it("dedupes tags case-insensitively and caps each at 32 chars", async () => {
		const { findByTestId } = render(RunNotes, {
			props: { run_id: "run-1", workspace: "default", session_id: "s1" },
		});
		const tagInput = (await findByTestId("notes-tag-input")) as HTMLInputElement;
		await waitFor(() =>
			expect((globalThis.fetch as unknown as { mock: { calls: unknown[][] } }).mock.calls.length).toBeGreaterThan(0),
		);
		await new Promise((r) => setTimeout(r, 10));

		await fireEvent.input(tagInput, { target: { value: "Foo, foo, FOO" } });
		await fireEvent.blur(tagInput);
		await waitFor(() => expect(putBodies.length).toBeGreaterThan(0));
		const last = putBodies[putBodies.length - 1] as { tags: string[] };
		expect(last.tags).toEqual(["foo"]);

		// Length cap.
		const long = "a".repeat(50);
		await fireEvent.input(tagInput, { target: { value: long } });
		await fireEvent.blur(tagInput);
		await waitFor(() => expect(putBodies.length).toBeGreaterThan(1));
		const last2 = putBodies[putBodies.length - 1] as { tags: string[] };
		expect(last2.tags.find((t) => t.startsWith("a"))?.length).toBe(32);
	});

	it("typing a label and blurring PUTs notes payload", async () => {
		const { findByTestId } = render(RunNotes, {
			props: { run_id: "run-1", workspace: "default", session_id: "s1" },
		});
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
