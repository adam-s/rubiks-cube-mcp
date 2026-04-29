import { describe, it, expect, beforeEach } from "vitest";
import { ui } from "$lib/stores/ui.svelte";

describe("ui.openWizard switches view to prompts", () => {
	beforeEach(() => {
		// Tests share the singleton store; reset wizard + view to a
		// known starting point. activePromptId/AgentId reset prevents
		// state from a sibling test bleeding the entry step.
		ui.wizardOpen = false;
		ui.activePromptId = null;
		ui.activeAgentId = null;
		ui.viewMode = "timeline";
	});

	it("from timeline view, opening the wizard switches to prompts", () => {
		expect(ui.viewMode).toBe("timeline");
		ui.openWizard({ promptId: null, agentId: null, startAt: "prompt" });
		expect(ui.viewMode).toBe("prompts");
		expect(ui.wizardOpen).toBe(true);
	});

	it("from prompts view it's a no-op on the view (already there)", () => {
		ui.viewMode = "prompts";
		ui.openWizard({});
		expect(ui.viewMode).toBe("prompts");
		expect(ui.wizardOpen).toBe(true);
	});

	it("the switch fires for every entry-step variant — `+ New prompt`, `+ New agent`, generic launch", () => {
		// "+ New prompt" path
		ui.viewMode = "timeline";
		ui.openWizard({ promptId: null, agentId: null, startAt: "prompt" });
		expect(ui.viewMode).toBe("prompts");
		ui.wizardOpen = false;

		// "+ New agent" path (no active prompt → starts at prompt)
		ui.viewMode = "timeline";
		ui.openWizard({ agentId: null, startAt: "agent" });
		expect(ui.viewMode).toBe("prompts");
		ui.wizardOpen = false;

		// "New run" (LaunchButton) — no hint, deepest pre-satisfied step
		ui.viewMode = "timeline";
		ui.openWizard();
		expect(ui.viewMode).toBe("prompts");
	});
});
