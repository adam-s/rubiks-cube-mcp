// Svelte 5 runes-based UI store. Exported as a single mutable object so other
// modules can import { ui } and read/write fields reactively.
import { browser } from "$app/environment";
import type { ActiveRunMeta } from "$lib/api";

// Per-loop summary mirrored from the backend. Updated by `loop_*` WS
// events (and bulk-fetched on mount + reconnect via
// EvolutionStore.active()). The TopBar STOP-ALL + SpendChip + every
// other loop-aware surface reads this single map; any state transition
// fires a WS event AND updates this map (see observability principle 3.5).
export interface LoopMeta {
	loop_id: string;
	workspace: string;
	target_prompt_id: string;
	iteration: number; // -1 before the first iteration starts
	iteration_budget: number;
	cost_used_usd: number;
	cost_budget_usd: number;
	last_score: number | null;
}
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

export type FocusKind = "run" | "prompt" | "agent" | "event";
export interface FocusedRef {
	kind: FocusKind;
	id: string;
	// Run focus carries the session for the WS subscription.
	session_id?: string;
	workspace?: string;
}

// Center-column toggle. "timeline" is the cube + timestrip + trace tree
// (the original run-centric view). "prompts" is the prompt-centric view
// where the prompt is the main subject and runs are listed under it.
// Both views stay mounted so neither destroys the other's local state on
// switch — see Shell.svelte.
export type CenterViewMode = "timeline" | "prompts";

// Wizard step ids. Order is fixed; the wizard *enters* at the deepest
// step that already-active context satisfies (active prompt → enter at
// "agent"; active prompt + active agent → enter at "run"; else "prompt").
export type WizardStep = "prompt" | "agent" | "run";

// Wizard step 3 is a fork: the agent we picked in step 2 either
// runs the prompt ONCE ("run-once") or is hired to ITERATE on it
// ("hire" → spawns an evolution loop). Default selected by the
// agent's kind (orchestrator → hire; everything else → run-once).
export type WizardRunMode = "run-once" | "hire";

export interface WizardDraft {
	// When non-null, the wizard is using an existing artifact rather than
	// creating one. The "Save & exit" / "Continue" CTAs at that step are
	// no-ops on the artifact and just advance.
	prompt_id?: string | null;
	prompt_version_id?: string | null;
	prompt_body?: string;
	prompt_name?: string;
	agent_id?: string | null;
	agent_name?: string;
	agent_provider?: string;
	agent_model?: string;
	agent_tool_set?: string;
	agent_kind?: string;
	run_max_turns?: number;
	run_budget?: number;
	run_seed?: number | null;
	run_fake_scenario?: string;
	// "hire" mode fields. Persisted on the draft so a back-then-forward
	// preserves user input across re-mounts of RunStep.
	run_mode?: WizardRunMode;
	hire_orchestrator_agent_id?: string;
	hire_solver_agent_id?: string;
	hire_iteration_budget?: number;
	hire_cost_budget_usd?: number;
	hire_score_target?: number | null;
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
	let activeRuns = $state<Map<string, ActiveRunMeta>>(new Map());
	// Loop equivalent of `activeRuns`. Populated by `loop_*` WS events
	// + `EvolutionStore.active()` on mount/reconnect; `bulkSetActiveLoops`
	// rebuilds it after a reconnect so missed events don't leave stale
	// entries in place.
	let activeLoops = $state<Map<string, LoopMeta>>(new Map());

	// EvolveDialog: open state + the prompt-version it targets. Stored
	// here so the dialog can be triggered from anywhere (VersionList row
	// action, deep link) without prop drilling.
	let evolveDialogOpen = $state<boolean>(false);
	let evolvePrefill = $state<{
		workspace: string;
		prompt_id: string;
		prompt_name?: string;
	} | null>(null);
	let currentT = $state<number | null>(null);
	let expandedTrace = $state<Set<string>>(new Set());
	let playing = $state<boolean>(false);
	let playbackSpeed = $state<number>(1);
	let timecodeMode = $state<"wall" | "index">("wall");
	// Replay mode: every individual cube move animates in full; the wall clock
	// pauses while an animation is in flight (see TimeStrip RAF guard +
	// CubePanel orchestrator). Persisted so a user who studies solves keeps the
	// affordance across reloads.
	let replayMode = $state<boolean>(loadLS<boolean>("replayMode", false));
	// Transient signal from the cube orchestrator: true while a move (or queue
	// of moves) is animating. Read by the timestrip's RAF loop to gate
	// `currentT` advancement when replay mode is on. Never persisted.
	let cubeAnimating = $state<boolean>(false);
	// Bumped by destructive ops (delete run/workspace/etc) to nudge the
	// Sidebar / Library lists to refetch. The websocket already covers run
	// start/end; this is for events the WS doesn't broadcast.
	let reloadVersion = $state<number>(0);

	// Center-column view toggle. The route loader treats prompts as the
	// canonical default; localStorage only covers pre-load/legacy entry
	// points. Timeline is preserved in URLs as `view=timeline`.
	let viewMode = $state<CenterViewMode>(loadLS<CenterViewMode>("viewMode", "prompts"));

	// Player-piano: when true, the dashboard applies UI commands
	// arriving over /ws/ui (an external driver — typically the
	// mcp_control MCP server — telling the UI where to navigate).
	// When false, commands still arrive but the dispatcher no-ops, so
	// the user retains manual control while the LLM is also driving.
	// Persisted so the user's preference survives reloads.
	let followLlm = $state<boolean>(loadLS<boolean>("followLlm", true));

	// Sidebar tab + VersionDetail tab live in `ui` so the player-piano
	// channel can drive them. They were originally local component
	// state, which made the dashboard "out of sync" with LLM intent
	// (an LLM that wanted to walk a user through "now look at the
	// runs tab of this prompt version" had no verb that worked).
	// Local effects (e.g. VersionDetail auto-switching to "diff" when
	// a compare pair is filled) keep working — they just write
	// `ui.vdTab` instead of a local rune.
	let sidebarTab = $state<"runs" | "library">("runs");
	let vdTab = $state<"body" | "runs" | "diff" | "iterations">("body");

	// PromptsView's top-level kind tab. The view splits into two
	// sub-views (target / coach) with kind-specific lists, stats, and
	// verbs — see PromptsView.svelte. Default lands on `target` because
	// that's the dominant authoring surface (the prompt being optimized
	// is the user's primary work; coach prompts are a meta-layer most
	// users touch rarely or never). Local state, no localStorage.
	let promptsHubTab = $state<"target" | "coach">("target");

	// Active prompt/agent for the prompts view + wizard. These are
	// *explicit user selections* — the PromptsView falls back to the
	// selected run's prompt_id when this is null (see PromptsView.svelte).
	let activePromptId = $state<string | null>(null);
	let activePromptVersionId = $state<string | null>(null);
	let activeAgentId = $state<string | null>(null);

	// Ephemeral: the version id armed as the "from" side of an active
	// diff. The "to" side is always `activePromptVersionId` (the version
	// currently being viewed). Diff is live iff `compareBaseId` is set
	// AND `compareBaseId !== activePromptVersionId`. Resets on prompt
	// switch (a version id is meaningless against a different prompt).
	let compareBaseId = $state<string | null>(null);

	// Unified create wizard. One dialog walks prompt → agent → run with
	// each step optionally short-circuited if active context already
	// satisfies it.
	let wizardOpen = $state<boolean>(false);
	let wizardStep = $state<WizardStep>("prompt");
	let wizardDraft = $state<WizardDraft>({});

	// When the focused run changes, the playback state of the prior run is
	// stale by definition: its currentT is a wall-clock value in another run's
	// nanosecond range, `playing` would carry over and silently auto-resume,
	// `cubeAnimating` could be stuck true if a tween was mid-flight, and the
	// RAF loop's `lastFrame` would be from minutes ago and the next tick would
	// jump forward by a giant dt. Reset all four atomically here so every
	// run-switch entry point (selectedRunId setter, focused setter, workspace
	// switch) can call this without re-deriving the rule.
	function resetPlaybackOnRunSwitch() {
		currentT = null;
		selectedEventId = null;
		playing = false;
		cubeAnimating = false;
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
			// activePromptId / activeAgentId / activePromptVersionId are
			// also workspace-scoped — a prompt id from workspace A is
			// meaningless under workspace B and would cause PromptDetail
			// to issue `GET /api/workspaces/B/prompts/<A's prompt id>`,
			// which 404s. Clear them alongside the run-shaped state.
			activePromptId = null;
			activePromptVersionId = null;
			activeAgentId = null;
			resetPlaybackOnRunSwitch();
		},
		get selectedSessionId() { return selectedSessionId; },
		set selectedSessionId(v) { selectedSessionId = v; },
		get selectedRunId() { return selectedRunId; },
		set selectedRunId(v) {
			if (v === selectedRunId) return;
			resetPlaybackOnRunSwitch();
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
		set autoFollow(v) {
			if (v === autoFollow) return;
			log("ui.autoFollow.set", v ? "engaged" : "disengaged (manual scrub)", () => ({ from: autoFollow, to: v }));
			autoFollow = v;
		},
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
			// Reset playback only when the underlying *run identity* changes.
			// Transitioning run→event (focusing an event within the same
			// run) must NOT reset — playback continues on the same run.
			// This setter writes `selectedRunId = v.id` via the closure var
			// (bypassing the selectedRunId setter), so the reset must live
			// here too for the RunRow click path.
			if (v?.kind === "run" && v.id !== selectedRunId) {
				resetPlaybackOnRunSwitch();
			}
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
		get activeRuns() { return activeRuns; },
		set activeRuns(v) { activeRuns = v; },
		get activeLoops() { return activeLoops; },
		set activeLoops(v) { activeLoops = v; },
		get evolveDialogOpen() { return evolveDialogOpen; },
		set evolveDialogOpen(v) { evolveDialogOpen = v; if (!v) evolvePrefill = null; },
		get evolvePrefill() { return evolvePrefill; },
		set evolvePrefill(v) { evolvePrefill = v; },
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
		// Unified write for "user just launched a run, start playing in
		// real time as events arrive". autoFollow keeps the playhead
		// pinned to the live tail; playing=true wakes the RAF loop so the
		// cube animates continuously between events. Both are cleared by
		// manual scrub (TimeStrip + Header handlers) and by run completion.
		startLivePlayback() {
			log("ui.startLivePlayback", "called", () => ({ wasPlaying: playing, wasFollowing: autoFollow }));
			autoFollow = true;
			playing = true;
		},
		get playbackSpeed() { return playbackSpeed; },
		set playbackSpeed(v) { playbackSpeed = v; },
		get timecodeMode() { return timecodeMode; },
		set timecodeMode(v) { timecodeMode = v; },
		get replayMode() { return replayMode; },
		set replayMode(v) {
			replayMode = v;
			saveLS("replayMode", v);
		},
		get cubeAnimating() { return cubeAnimating; },
		set cubeAnimating(v) { cubeAnimating = v; },
		get followLlm() { return followLlm; },
		set followLlm(v) {
			if (v === followLlm) return;
			followLlm = v;
			saveLS("followLlm", v);
		},
		get sidebarTab() { return sidebarTab; },
		set sidebarTab(v) { sidebarTab = v; },
		get vdTab() { return vdTab; },
		set vdTab(v) { vdTab = v; },
		get promptsHubTab() { return promptsHubTab; },
		set promptsHubTab(v) { promptsHubTab = v; },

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

		get reloadVersion() { return reloadVersion; },
		bumpReload() { reloadVersion += 1; },

		get viewMode() { return viewMode; },
		set viewMode(v) {
			if (v === viewMode) return;
			viewMode = v;
			saveLS("viewMode", v);
		},
		toggleViewMode() {
			this.viewMode = viewMode === "timeline" ? "prompts" : "timeline";
		},

		get activePromptId() { return activePromptId; },
		set activePromptId(v) {
			if (v === activePromptId) return;
			activePromptId = v;
			// Clear the version pin when the prompt itself changes — a
			// version id is meaningless against a different prompt.
			if (activePromptVersionId !== null) activePromptVersionId = null;
			// Same reason: disarm any compare base.
			compareBaseId = null;
		},
		get activePromptVersionId() { return activePromptVersionId; },
		set activePromptVersionId(v) { activePromptVersionId = v; },
		get activeAgentId() { return activeAgentId; },
		set activeAgentId(v) { activeAgentId = v; },

		// Compare base — the "from" side of an active diff. The "to" side
		// is always activePromptVersionId. Single nullable id; setting it
		// to non-null with a different active opens the diff live.
		get compareBaseId() { return compareBaseId; },
		set compareBaseId(v) { compareBaseId = v; },

		get wizardOpen() { return wizardOpen; },
		set wizardOpen(v) {
			wizardOpen = v;
			if (!v) wizardDraft = {};
		},
		get wizardStep() { return wizardStep; },
		set wizardStep(v) { wizardStep = v; },
		get wizardDraft() { return wizardDraft; },
		set wizardDraft(v) { wizardDraft = v; },

		// Open the wizard at the deepest step the *given* context satisfies.
		// Callers pass an explicit hint — usually `{}` for a "+ New" button
		// from a generic surface, or `{ promptId: ... }` to lock a step.
		// The wizard reads ui.activePromptId / ui.activeAgentId as fallback,
		// so the hint is only needed when the caller knows more than the
		// store (e.g. PromptInspector's "Use in new run" wants the version
		// pinned even when activePromptId already points at the same prompt).
		//
		// The wizard is the canonical "general create" surface — prompt /
		// agent / run all live as a hierarchy in the prompts view, so we
		// switch the underlying view to prompts before opening. This way
		// closing the wizard lands the user on the management surface
		// instead of dropping them back into a timeline that has no
		// connection to what they just created. Contextual launches from
		// the inspectors (Re-run, Sweep, AgentInspector "New run",
		// "+ New version") use `launchPrefill` + LauncherDialog instead
		// and are deliberately *not* routed through here, so this
		// transition is scoped to the general-create flows only.
		openWizard(hint?: {
			promptId?: string | null;
			promptVersionId?: string | null;
			agentId?: string | null;
			startAt?: WizardStep;
		}) {
			this.viewMode = "prompts";
			const pid = hint?.promptId ?? activePromptId;
			const aid = hint?.agentId ?? activeAgentId;
			const draft: WizardDraft = {
				prompt_id: pid ?? undefined,
				prompt_version_id: hint?.promptVersionId ?? activePromptVersionId ?? undefined,
				agent_id: aid ?? undefined,
			};
			wizardDraft = draft;
			if (hint?.startAt) {
				wizardStep = hint.startAt;
			} else if (pid && aid) {
				wizardStep = "run";
			} else if (pid) {
				wizardStep = "agent";
			} else {
				wizardStep = "prompt";
			}
			wizardOpen = true;
		},

		// ---- Phase 6: method-led transition API -----------------------------
		//
		// Named verbs for the cross-store transitions. Each method delegates to
		// the existing setter so the cascade rules in those setters keep
		// applying — selection methods clear playback, workspace switches clear
		// run/session/event/active{Prompt,Agent} ids, etc. New code should
		// prefer these methods over raw setters; the setters remain for
		// backwards compatibility with existing component code.

		setWorkspace(id: string | null) {
			this.selectedWorkspaceId = id;
		},
		setSession(id: string | null) {
			this.selectedSessionId = id;
		},
		setRun(id: string | null) {
			this.selectedRunId = id;
		},
		setEvent(id: string | null) {
			this.selectedEventId = id;
		},
		setFocused(ref: FocusedRef | null) {
			this.focused = ref;
		},
		clearSelection() {
			this.focused = null;
		},

		play() {
			this.playing = true;
		},
		pause() {
			this.playing = false;
		},
		scrubTo(t: number | null) {
			this.currentT = t;
			autoFollow = false;
		},
		setSpeed(s: number) {
			this.playbackSpeed = s;
		},
		setReplayMode(b: boolean) {
			this.replayMode = b;
		},

		setActivePrompt(id: string | null, versionId?: string | null) {
			this.activePromptId = id;
			if (versionId !== undefined) this.activePromptVersionId = versionId;
		},
		setActiveAgent(id: string | null) {
			this.activeAgentId = id;
		},
	};
}

export const ui = createUiStore();
export type UiStore = ReturnType<typeof createUiStore>;
