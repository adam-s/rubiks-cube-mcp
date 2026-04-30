# State & config

How state and configuration are organized across the backend (Python) and
the dashboard frontend (Svelte 5). Principle-first; line-numbered citations
rot, so the *shape* is what matters.

## Backend

### Source of truth: the filesystem

There is no database. The data dir is the entire backend state:

- `RUBIKS_DATA_DIR` (or `$XDG_DATA_HOME/rubiks-cube-mcp`, or
  `~/.local/share/rubiks-cube-mcp`) — resolved in `observe.paths.data_dir()`.
- Under it: `workspaces/<id>/` containing `workspace.json` plus
  `prompts/`, `agents/`, `sessions/<sid>/runs/<rid>.jsonl`, `notes/`.
- `debug.jsonl` lives at the data-dir root.

Reads are direct file reads. Writes go through `atomic_write_json`
(temp + rename). A per-workspace file lock (`workspace_write_lock`)
serializes concurrent mutations within a workspace.

### Asset stores: the API surface for callers

Every domain object — `Prompt`, `Agent`, `Workspace` — has a corresponding
store under `packages/observe/src/observe/` that exposes `list / get / put
/ delete / exists`. **Client code (dashboard, MCP tools, harness) reaches
for the store, not the filesystem.** Inside the `observe` package,
implementations themselves use `atomic_write_json` + `workspace_write_lock`
as the underlying primitive — that's an implementation detail, not an
escape hatch for callers. `put` is idempotent: same body+name → no-op;
otherwise appends a new version (prompts) or merges fields (workspaces).
Head pointers (`head_version_id`) advance forward; there is no built-in
"set head" affordance.

### Configuration: env vars + per-workspace JSON

Two layers, in increasing specificity:

1. **Process env**, read at module import or call time:
   - `RUBIKS_DATA_DIR` — relocate the entire data root.
   - `RUBIKS_DEBUG` — `0` to silence the debug timeline (default on).
   - `RUBIKS_DASHBOARD_ALLOW_LAUNCH=1` — required to enable any mutating
     dashboard endpoint. Default-off; `make serve` sets it.
   - `RUBIKS_WORKSPACE / _SESSION_ID / _RUN_ID` — propagated to MCP/tool
     subprocesses so they can append to the active run's debug stream.
2. **Workspace JSON** at `workspaces/<id>/workspace.json` —
   `default_provider`, `default_model`, `default_tool_set`. These fill in
   `LaunchSpec` fields the caller didn't supply (see
   `dashboard.control.assert_launch_allowed` and the spec resolution that
   follows it). Workspace defaults are workspace-scoped configuration, not
   process config.

### Realtime: pub/sub over the JSONL files

The dashboard's `Hub` watches each subscribed session's `runs/` dir on a
poll loop, reads byte-deltas, and fans out parsed events to WebSocket
subscribers. The session channel is recoverable purely by re-reading the
file. The workspace channel adds an `epoch` + monotonic `seq` per
publication and a ring buffer; reconnecting clients send
`?since_epoch=&since_seq=` and either resume or are told to resync. There
is no in-memory event log on the server beyond the resume ring — JSONL
remains the durable record.

## Svelte

### Two stores, two responsibilities

- **Asset stores** (`web/src/lib/assets/{Prompt,Agent,Workspace,Run,ModelRegistry}Store.ts`)
  — the only path through which the frontend talks to `/api`. They
  dedupe in-flight requests, cache results, and emit typed values.
  **Components do not call `fetch()` directly.** A component that wants
  prompt data calls `promptStore.list()` / `promptStore.get(id)`.
- **UI store** (`web/src/lib/stores/ui.svelte.ts`) — a single Svelte 5
  runes object holding selection, focus, view mode, playback state,
  filters, wizard state. Components read fields via the exported `ui`
  proxy and write through its setters.

### Cascading setters are the consistency mechanism

Setters in `ui` enforce invariants that would otherwise belong in
component effects. The pattern: a setter writes the field *and* nulls
out anything that becomes meaningless. Examples:

- `selectedWorkspaceId =` → clears `selectedSessionId`, `selectedRunId`,
  `selectedEventId`, `focused`, and `active{PromptId,PromptVersionId,
  AgentId}` (everything is workspace-scoped).
- `selectedRunId =` (when changing) → calls `resetPlaybackOnRunSwitch()`
  to stop playback, clear `currentT`, drop `cubeAnimating`.
- `activePromptId =` → clears `activePromptVersionId` and
  `promptsCompareIds` (a version id is meaningless against a different
  prompt).

When you add a new field to `ui`, the question to ask is "what does this
field implicitly depend on?" — and put that dependency in the *upstream*
setter, not in a downstream `$effect`.

### Persistence: localStorage, prefixed

Anything we want to survive a reload goes through `loadLS / saveLS` (or
`loadSet / saveSet` for `Set<string>`) with the `rubiks-dash:` prefix.
The canonical list of persisted fields is wherever `loadLS` /
`saveLS` are called — grep for those to find current state. Examples
of what's typically persisted: sidebar width, theme, view mode,
filter sets. Transient state (`selectedRunId`, `currentT`,
`wizardOpen`, etc.) is **not** persisted — URL hydration covers
reload of the things that should survive.

### URL is its own state surface

`web/src/routes/+page.ts` hydrates `workspace / session / run / view`
from query params on load, validates the workspace still exists, and
pushes the values through `ui` setters. The URL is read once at load,
not continuously synced — components mutate `ui` and the URL is *not*
automatically updated. If you want a deep-linkable interaction, add it to
the `+page.ts` reader and (optionally) a `pushState` writer; otherwise
treat `ui` as session-scoped.

### Realtime on the client

`web/src/lib/realtime/socket.svelte.ts` creates per-workspace and
per-session sockets. They expose `events`, `recent`, and `status`
reactive fields; components derive against them. The session socket
reads from `selectedSessionId` and tears down when the selection
changes.

### Wizard state

The wizard has *both* persistent context (`ui.activePromptId`,
`activePromptVersionId`, `activeAgentId`) and ephemeral draft
(`ui.wizardDraft`). On open, `openWizard(hint?)` decides the entry step
based on which active fields are filled, and seeds `wizardDraft` from
the hint plus active context. Each step's `commit` updates the active
fields *and* may bump `ui.reloadVersion` so subsequent steps see the
freshly-minted artifact. The `RunStep` reads from the active fields, not
the draft, for the launch payload — the draft is a UI scratchpad.

## When to put state where

- **On disk** if it has to survive process restart and be visible to other
  tools (CLI, replay, export).
- **In a workspace.json field** if it parameterizes future operations
  within that workspace.
- **In an env var** if it's a developer-machine concern (data root,
  debug toggle, allowed-mutations gate).
- **In `ui`** if it's per-tab UI state (selection, view mode, what's
  expanded) — but go through a setter and consider what the cascade
  should clear.
- **In `localStorage`** (via `loadLS/saveLS`) if it's UI state that
  should survive a reload and isn't already in the URL.
- **In the URL** if it's deep-linkable: a teammate clicking the link
  should land on the same view.

If you find yourself reaching for two of these for the same value, the
choice is wrong — pick the one with the longest meaningful lifetime and
have the others derive from it.
