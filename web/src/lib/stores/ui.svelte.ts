// Svelte 5 runes-based UI store. Exported as a single mutable object so other
// modules can import { ui } and read/write fields reactively.
import { browser } from "$app/environment";
import type { ActiveRunMeta } from "$lib/api";
import { log } from "$lib/debug";

const LS_PREFIX = "rubiks-dash:";

// One-time migration: an earlier schema persisted "project*" keys
// (rubiks-dash:filters.projects, rubiks-dash:selectedProjectId, ...). After
// renaming, these keys lingered forever. Scan and remove any rubiks-dash:*
// key whose name contains "project" (case-insensitive). Idempotent.
function migrateLegacyProjectKeys(): void {
	if (typeof localStorage === "undefined") return;
	try {
		const toRemove: string[] = [];
		for (const k of Object.keys(localStorage)) {
			if (!k.startsWith(LS_PREFIX)) continue;
			if (k.toLowerCase().includes("project")) toRemove.push(k);
		}
		for (const k of toRemove) {
			try { localStorage.removeItem(k); } catch { /* ignore */ }
		}
	} catch {
		/* ignore */
	}
}
migrateLegacyProjectKeys();

function loadLS<T>(key: string, fallback: T): T {
	if (!browser) return fallback;
	try {
		const raw = localStorage.getItem(LS_PREFIX + key);
		if (raw === null) return fallback;
		return JSON.parse(raw) as T;
	} catch {
		return fallback;
	}
}
function saveLS(key: string, val: unknown): void {
	if (!browser) return;
	try {
		localStorage.setItem(LS_PREFIX + key, JSON.stringify(val));
	} catch {
		/* ignore */
	}
}

function loadSet(key: string): Set<string> {
	const arr = loadLS<string[]>(key, []);
	return new Set(arr);
}
function saveSet(key: string, val: Set<string>): void {
	saveLS(key, Array.from(val));
}

export type FocusKind = "run" | "prompt" | "agent" | "event";
export interface FocusedRef {
	kind: FocusKind;
	id: string;
	// Run focus carries the session for the WS subscription.
	session_id?: string;
	workspace?: string;
}

export interface SidebarFilters {
	providers: Set<string>;
	statuses: Set<string>;
	workspaces: Set<string>;
}

function createUiStore() {
	let selectedWorkspaceId = $state<string | null>(null);
	let selectedSessionId = $state<string | null>(null);
	let selectedRunId = $state<string | null>(null);
	let selectedEventId = $state<string | null>(null);
	let expandedEventIds = $state<Set<string>>(new Set());
	let activeKindFilters = $state<Set<string>>(new Set());
	let activeToolFilters = $state<Set<string>>(new Set());
	let searchQuery = $state<string>("");
	let autoFollow = $state<boolean>(true);
	let mobileNavOpen = $state<boolean>(false);
	let sidebarWidth = $state<number>(loadLS<number>("sidebarWidth", 280));
	let theme = $state<"light" | "dark">(loadLS<"light" | "dark">("theme", "dark"));

	let focused = $state<FocusedRef | null>(null);
	let launchDialogOpen = $state<boolean>(false);
	let launchPrefill = $state<{ agent_id?: string; prompt_id?: string; prompt_version_id?: string; mode?: "single" | "sweep" } | null>(null);
	let newWorkspaceDialogOpen = $state<boolean>(false);
	// Delete-workspace dialog target. `null` = closed; a string = the
	// workspace id whose deletion the user is confirming. Storing the id
	// rather than a boolean lets the dialog know exactly what it's acting
	// on without a separate "current target" state.
	let deleteWorkspaceTarget = $state<string | null>(null);
	let librarySection = $state<"runs" | "prompts" | "agents">("runs");
	let activeRuns = $state<Map<string, ActiveRunMeta>>(new Map());
	let sidebarFilters = $state<SidebarFilters>({
		providers: loadSet("filters.providers"),
		statuses: loadSet("filters.statuses"),
		workspaces: loadSet("filters.workspaces"),
	});
	let currentT = $state<number | null>(null);
	let expandedTrace = $state<Set<string>>(new Set());
	let playing = $state<boolean>(false);
	let playbackSpeed = $state<number>(1);
	let timecodeMode = $state<"wall" | "index">("wall");
	// Bumped by destructive ops (delete run/workspace/etc) to nudge the
	// Sidebar / Library lists to refetch. The websocket already covers run
	// start/end; this is for events the WS doesn't broadcast.
	let reloadVersion = $state<number>(0);

	function persistFilters() {
		saveSet("filters.providers", sidebarFilters.providers);
		saveSet("filters.statuses", sidebarFilters.statuses);
		saveSet("filters.workspaces", sidebarFilters.workspaces);
	}

	return {
		get selectedWorkspaceId() { return selectedWorkspaceId; },
		set selectedWorkspaceId(v) {
			if (v === selectedWorkspaceId) return;
			selectedWorkspaceId = v;
			// Switching workspaces invalidates everything we knew about the
			// prior workspace's runs. Clear focus and the run/session/event
			// selection so the inspector doesn't issue requests for the old
			// run id under the new workspace's URL — which 404s
			// (`/api/workspaces/<NEW>/sessions/<OLDSID>/runs/<OLDRID>/summary`)
			// and lights up the inspector with a wall of error toast.
			//
			// The focused setter writes the closure var directly (not via
			// this setter), so its workspace-from-focus cascade isn't
			// affected by this clear.
			selectedSessionId = null;
			selectedRunId = null;
			selectedEventId = null;
			focused = null;
		},
		get selectedSessionId() { return selectedSessionId; },
		set selectedSessionId(v) { selectedSessionId = v; },
		get selectedRunId() { return selectedRunId; },
		set selectedRunId(v) {
			selectedRunId = v;
			if (v) focused = { kind: "run", id: v, session_id: selectedSessionId ?? undefined, workspace: selectedWorkspaceId ?? undefined };
			else if (focused?.kind === "run") focused = null;
		},
		get selectedEventId() { return selectedEventId; },
		set selectedEventId(v) {
			selectedEventId = v;
			if (v) focused = { kind: "event", id: v };
			else if (focused?.kind === "event") focused = null;
		},
		get expandedEventIds() { return expandedEventIds; },
		set expandedEventIds(v) { expandedEventIds = v; },
		get activeKindFilters() { return activeKindFilters; },
		set activeKindFilters(v) { activeKindFilters = v; },
		get activeToolFilters() { return activeToolFilters; },
		set activeToolFilters(v) { activeToolFilters = v; },
		get searchQuery() { return searchQuery; },
		set searchQuery(v) { searchQuery = v; },
		get autoFollow() { return autoFollow; },
		set autoFollow(v) { autoFollow = v; },
		get mobileNavOpen() { return mobileNavOpen; },
		set mobileNavOpen(v) { mobileNavOpen = v; },
		get sidebarWidth() { return sidebarWidth; },
		set sidebarWidth(v) {
			sidebarWidth = v;
			saveLS("sidebarWidth", v);
		},
		get theme() { return theme; },
		set theme(v) {
			theme = v;
			saveLS("theme", v);
		},

		get focused() { return focused; },
		set focused(v) {
			focused = v;
			if (v?.kind === "run") {
				selectedRunId = v.id;
				if (v.session_id) selectedSessionId = v.session_id;
				if (v.workspace) selectedWorkspaceId = v.workspace;
				selectedEventId = null;
			} else if (v?.kind === "event") {
				selectedEventId = v.id;
			} else if (v === null) {
				// `focused = null` is the "nothing selected" sentinel. Anything
				// run-shaped — selectedRunId, selectedSessionId, selectedEventId
				// — must also clear, otherwise the URL ends up with a session
				// param hanging off a workspace+nothing state, and the next
				// reload re-hydrates a half-stale tuple. (The session was
				// originally not cleared here; the stale-URL self-heal in
				// RunInspector exposed the gap.)
				selectedRunId = null;
				selectedSessionId = null;
				selectedEventId = null;
			}
		},
		get launchDialogOpen() { return launchDialogOpen; },
		set launchDialogOpen(v) { launchDialogOpen = v; if (!v) launchPrefill = null; },
		get launchPrefill() { return launchPrefill; },
		set launchPrefill(v) { launchPrefill = v; },
		get newWorkspaceDialogOpen() { return newWorkspaceDialogOpen; },
		set newWorkspaceDialogOpen(v) { newWorkspaceDialogOpen = v; },
		get deleteWorkspaceTarget() { return deleteWorkspaceTarget; },
		set deleteWorkspaceTarget(v) { deleteWorkspaceTarget = v; },
		get librarySection() { return librarySection; },
		set librarySection(v) { librarySection = v; },
		get activeRuns() { return activeRuns; },
		set activeRuns(v) { activeRuns = v; },
		get sidebarFilters() { return sidebarFilters; },
		set sidebarFilters(v) { sidebarFilters = v; persistFilters(); },
		get currentT() { return currentT; },
		set currentT(v) {
			// Light log — just noteworthy when v is null or jumps massively.
			if (v === null || currentT === null) {
				log("ui.currentT.set", "edge write", () => ({ from: currentT, to: v }));
			}
			currentT = v;
		},
		get expandedTrace() { return expandedTrace; },
		set expandedTrace(v) { expandedTrace = v; },
		toggleTrace(id: string) {
			const next = new Set(expandedTrace);
			if (next.has(id)) next.delete(id); else next.add(id);
			expandedTrace = next;
		},
		get playing() { return playing; },
		set playing(v) {
			log("ui.playing.set", "write", () => ({ from: playing, to: v, stack: new Error().stack?.split("\n").slice(1, 6).join(" | ") }));
			playing = v;
		},
		get playbackSpeed() { return playbackSpeed; },
		set playbackSpeed(v) { playbackSpeed = v; },
		get timecodeMode() { return timecodeMode; },
		set timecodeMode(v) { timecodeMode = v; },

		toggleExpanded(id: string) {
			const next = new Set(expandedEventIds);
			if (next.has(id)) next.delete(id);
			else next.add(id);
			expandedEventIds = next;
		},
		toggleKindFilter(kind: string) {
			const next = new Set(activeKindFilters);
			if (next.has(kind)) next.delete(kind);
			else next.add(kind);
			activeKindFilters = next;
		},
		toggleToolFilter(tool: string) {
			const next = new Set(activeToolFilters);
			if (next.has(tool)) next.delete(tool);
			else next.add(tool);
			activeToolFilters = next;
		},
		clearKindFilters() { activeKindFilters = new Set(); },
		clearToolFilters() { activeToolFilters = new Set(); },

		toggleSidebarFilter(group: keyof SidebarFilters, value: string) {
			const cur = new Set(sidebarFilters[group]);
			if (cur.has(value)) cur.delete(value);
			else cur.add(value);
			sidebarFilters = { ...sidebarFilters, [group]: cur };
			persistFilters();
		},
		clearSidebarFilters() {
			sidebarFilters = { providers: new Set(), statuses: new Set(), workspaces: new Set() };
			persistFilters();
		},

		get reloadVersion() { return reloadVersion; },
		bumpReload() { reloadVersion += 1; },
	};
}

export const ui = createUiStore();
export type UiStore = ReturnType<typeof createUiStore>;
