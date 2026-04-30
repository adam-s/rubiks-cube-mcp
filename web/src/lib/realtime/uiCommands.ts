/**
 * Player-piano dispatcher.
 *
 * The dashboard subscribes to `/ws/ui` (one channel for the whole
 * tab, un-scoped by workspace) and applies every command through the
 * existing `ui` setter cascade in `web/src/lib/stores/ui.svelte.ts`.
 * No parallel state path — invariants like "workspace switch clears
 * active prompt" or "selectedRunId change resets playback" come for
 * free because the setters already enforce them.
 *
 * The `followLlm` field on `ui` gates this whole path. Toggle off →
 * commands are received but not applied (the user retains manual
 * control of the dashboard while an external driver is running).
 */

import { ui } from "$lib/stores/ui.svelte";
import { log } from "$lib/debug";
import { noteApplied } from "$lib/realtime/pianoController.svelte";

export interface UiNavigateCommand {
	type: "navigate";
	payload: {
		workspace?: string | null;
		session_id?: string | null;
		run_id?: string | null;
	};
}

export interface UiSetViewCommand {
	type: "set_view";
	payload: { mode: "timeline" | "prompts" | "docs" };
}

export interface UiSetWorkspaceCommand {
	type: "set_workspace";
	payload: { workspace: string };
}

export interface UiSetCompareCommand {
	type: "set_compare";
	payload: {
		workspace: string;
		prompt_id: string;
		version_a: string;
		version_b: string;
	};
}

export interface UiSetActivePromptCommand {
	type: "set_active_prompt";
	payload: {
		workspace?: string | null;
		prompt_id: string;
		version_id?: string | null;
	};
}

// Narration verbs — let an external driver walk a run turn-by-turn.

export interface UiScrubToCommand {
	type: "scrub_to";
	payload: { t: number };
}

export interface UiFocusEventCommand {
	type: "focus_event";
	payload: { event_id: string };
}

export interface UiSetPlayingCommand {
	type: "set_playing";
	payload: { playing: boolean };
}

// Tab + dialog verbs — the surfaces that used to live as local
// component state are now in `ui` (sidebarTab, vdTab) so they're
// player-piano-driveable. Dialog flags were already in `ui` but had
// no verb to flip them.

export interface UiSetSidebarTabCommand {
	type: "set_sidebar_tab";
	payload: { tab: "runs" | "library" };
}

export interface UiSetVdTabCommand {
	type: "set_vd_tab";
	payload: { tab: "body" | "runs" | "diff" | "iterations" };
}

type DialogName = "launcher" | "wizard" | "new_workspace" | "mobile_nav";

export interface UiOpenDialogCommand {
	type: "open_dialog";
	payload: { dialog: DialogName };
}

export interface UiCloseDialogCommand {
	type: "close_dialog";
	payload: { dialog: DialogName };
}

export type UiCommand =
	| UiNavigateCommand
	| UiSetViewCommand
	| UiSetWorkspaceCommand
	| UiSetCompareCommand
	| UiSetActivePromptCommand
	| UiScrubToCommand
	| UiFocusEventCommand
	| UiSetPlayingCommand
	| UiSetSidebarTabCommand
	| UiSetVdTabCommand
	| UiOpenDialogCommand
	| UiCloseDialogCommand;

export function applyUiCommand(cmd: UiCommand): void {
	if (!ui.followLlm) {
		log("uiCommands.apply", "skipped (followLlm off)", () => ({ type: cmd.type }));
		return;
	}
	log("uiCommands.apply", cmd.type, () => ({ payload: cmd.payload }));
	// Driver-presence signal: every applied command marks the dashboard
	// as "being driven" for 2s. The TopBar follow chip lights up; any
	// future affordance reads `piano.isDriving` from the same seam.
	noteApplied(cmd.type);
	switch (cmd.type) {
		case "navigate": {
			const { workspace, session_id, run_id } = cmd.payload;
			// Order matters: workspace setter cascades clear session/run,
			// so set workspace FIRST, then session, then run. Matches the
			// shape +page.ts uses on URL hydration.
			if (workspace) ui.setWorkspace(workspace);
			if (session_id) ui.setSession(session_id);
			if (run_id) ui.setRun(run_id);
			return;
		}
		case "set_view": {
			ui.viewMode = cmd.payload.mode;
			return;
		}
		case "set_workspace": {
			ui.setWorkspace(cmd.payload.workspace);
			return;
		}
		case "set_compare": {
			// Diff context now lives in two scalar fields:
			//   ui.compareBaseId          → version_a (the "from" / "compared against")
			//   ui.activePromptVersionId  → version_b (the "to" / currently viewed)
			// The diff is rendered live whenever both are set and differ.
			// Setting activePromptId first ensures the prompts view's
			// effective-prompt resolves to the right prompt before the
			// version-scoped writes land. Surface the diff tab so the
			// player-piano caller's intent ("compare these") is visible
			// immediately — equivalent to a user clicking a diff button.
			ui.activePromptId = cmd.payload.prompt_id;
			ui.compareBaseId = cmd.payload.version_a;
			ui.activePromptVersionId = cmd.payload.version_b;
			ui.vdTab = "diff";
			return;
		}
		case "set_active_prompt": {
			const { workspace, prompt_id, version_id } = cmd.payload;
			if (workspace) ui.setWorkspace(workspace);
			ui.setActivePrompt(prompt_id, version_id);
			return;
		}
		case "scrub_to": {
			// Direct write to ui.currentT. The setter already handles
			// edge cases (null transitions log) and downstream reactives
			// (TimeStripHeader auto-disengages autoFollow on a manual
			// scrub) fire automatically.
			ui.currentT = cmd.payload.t;
			return;
		}
		case "focus_event": {
			ui.selectedEventId = cmd.payload.event_id;
			return;
		}
		case "set_playing": {
			ui.playing = cmd.payload.playing;
			return;
		}
		case "set_sidebar_tab": {
			ui.sidebarTab = cmd.payload.tab;
			return;
		}
		case "set_vd_tab": {
			ui.vdTab = cmd.payload.tab;
			return;
		}
		case "open_dialog": {
			setDialog(cmd.payload.dialog, true);
			return;
		}
		case "close_dialog": {
			setDialog(cmd.payload.dialog, false);
			return;
		}
	}
}

// One mapping from dialog name → ui flag. Used by both open and close
// branches; keeps the frontend's knowledge of which name maps to which
// rune in one place.
function setDialog(name: DialogName, open: boolean): void {
	switch (name) {
		case "launcher":
			ui.launchDialogOpen = open;
			return;
		case "wizard":
			ui.wizardOpen = open;
			return;
		case "new_workspace":
			ui.newWorkspaceDialogOpen = open;
			return;
		case "mobile_nav":
			ui.mobileNavOpen = open;
			return;
	}
}
