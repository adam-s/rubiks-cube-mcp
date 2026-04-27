# Asset management — the unified bucket model

Every persistent thing in this system is an *asset*: workspaces, prompts,
agents, sessions, runs, models. Each bucket exposes the same five-method
shape on both sides of the wire — Python `AssetStore[T]` Protocol on the
backend, mirrored TypeScript stores on the frontend. New buckets
(datasets, evaluators, reports, sweeps) drop in without bespoke wiring.

Reads alongside [data-inventory.md](data-inventory.md) (schemas) and
[dashboard-wireframes.md](../design/dashboard-wireframes.md) (UI surfaces).

## The buckets we have today

| Bucket | Scope | Mutability | Has versions | Storage |
| --- | --- | --- | --- | --- |
| **Workspace** | global | CRUD | n | `workspaces/<id>/workspace.json` |
| **Prompt** | workspace-scoped | CRUD; new body → new version | **yes** | `workspaces/<w>/prompts/<id>.json` |
| **Agent** | workspace-scoped | CRUD | n (yet) | `workspaces/<w>/agents/<id>.json` |
| **Session** | workspace-scoped | append-only; auto-created per launch | n | `workspaces/<w>/sessions/<id>/` |
| **Run** | session-scoped | append-only JSONL; *cancellable* | n | `<session>/runs/<id>.jsonl` |
| **Model** | global | read-only (pricing/capabilities) | n | `packages/observe/data/models.yaml` |

Plus one **non-bucket sidecar** that travels with a Run:

- **Run notes** — `<run_id>.notes.json` next to the JSONL. Mutable,
  rare write, holds label + tags + score + comments. Not its own
  bucket because it's 1:1 with a Run and never queried independently.

## The on-disk layout

```text
<data_root>/                            # $RUBIKS_DATA_DIR || $XDG_DATA_HOME/rubiks-cube-mcp
  workspaces/
    <workspace_id>/
      workspace.json                    # id, name, defaults
      prompts/<prompt_id>.json
      agents/<agent_id>.json
      sessions/<session_id>/
        runs/
          <run_id>.jsonl                # append-only trajectory
          <run_id>.notes.json           # mutable sidecar
```

Code-shipped: `packages/observe/data/models.yaml` (read-only registry,
ships with the repo). The frontend reads it via `GET /api/models`.

## The contract

### Backend — `AssetStore[T]` Protocol

A typed Protocol; every concrete store implements it. Verbs that don't
apply to a given bucket (e.g. `put` on the read-only ModelRegistry)
raise `NotImplementedError` rather than silently no-op.

```py
# packages/observe/src/observe/assets.py
from typing import Protocol, TypeVar
T = TypeVar("T")

class AssetStore(Protocol[T]):
    def list(self, *, workspace: str | None = None) -> list[T]: ...
    def get(self, asset_id: str, *, workspace: str | None = None) -> T: ...
    def put(self, asset: T, *, workspace: str | None = None) -> T: ...
    def delete(self, asset_id: str, *, workspace: str | None = None) -> None: ...
    def exists(self, asset_id: str, *, workspace: str | None = None) -> bool: ...
```

Five methods, not the larger CRUD vocabulary, because **`put` is
upsert-shaped**: it creates if missing, updates if present, returns
the canonical record either way. Versioned buckets (Prompt) keep
their version-chain semantics inside `put` — body change appends a
new version with `parent_version_id` set; identical body is
idempotent.

| Bucket | Module | Class |
| --- | --- | --- |
| Workspace | `observe/workspaces.py` | `WorkspaceStore` |
| Prompt | `observe/prompts.py` | (function-shaped today; refactor to `PromptStore` is future work) |
| Agent | `observe/agents.py` | (function-shaped today) |
| Session | `observe/reader.py` (list-only via `list_sessions`) | — |
| Run | `observe/reader.py` (list/read) + `observe/notes.py` (sidecar) | — |
| Model | `observe/models.py` (read-only) | — |

**Status:** the Protocol and `WorkspaceStore` are live. The remaining
buckets work today through their existing function-shaped helpers and
will be migrated behind matching `*Store` classes incrementally — the
five-method contract is the target shape, not yet the universal one.
The frontend already enforces the shape on its side.

### API surface — uniform routes

```text
# Workspace (global)
GET    /api/workspaces
POST   /api/workspaces
GET    /api/workspaces/{id}
PUT    /api/workspaces/{id}

# Workspace-scoped buckets
GET    /api/workspaces/{w}/prompts
POST   /api/workspaces/{w}/prompts                  # create OR new version (id-in-body)
GET    /api/workspaces/{w}/prompts/{id}
GET    /api/workspaces/{w}/agents
POST   /api/workspaces/{w}/agents
PUT    /api/workspaces/{w}/agents/{id}
GET    /api/workspaces/{w}/agents/{id}

# Session/Run reads
GET    /api/workspaces/{w}/runs/recent?limit=N
POST   /api/workspaces/{w}/runs                     # LaunchSpec → one or many runs

# Run-scoped verbs and sidecar
POST   /api/runs/{run_id}/cancel
GET    /api/runs/active
GET    /api/runs/{run_id}/notes
PUT    /api/runs/{run_id}/notes

# Global registry
GET    /api/models
```

Conventions:

- Every path-param id is validated through `_safe_slug()`; bad ids → 400.
- Run-id-only routes scan `workspaces/*/sessions/*/runs/<id>.jsonl` for
  the match. First hit wins; collision risk is nil at single-user scale.
- The `default` workspace is auto-seeded on first GET to `/api/workspaces`.
- WebSocket topics: `workspace:<id>` and `session:<workspace>:<session_id>`.

### Frontend — mirror stores

`web/src/lib/assets/` — one TypeScript module per bucket, identical
method names to the Protocol:

```ts
// web/src/lib/assets/PromptStore.ts
export class PromptStore {
  list(opts: { workspace: string }): Promise<Prompt[]>;
  get(id: string, opts: { workspace: string }): Promise<Prompt>;
  put(prompt: PromptInput, opts: { workspace: string }): Promise<Prompt>;
  delete(id: string, opts: { workspace: string }): Promise<void>;
  exists(id: string, opts: { workspace: string }): Promise<boolean>;
}
export const promptStore = new PromptStore();
```

Each store is a thin `apiFetch` wrapper — no caching layer. The shared
fetch helper in `web/src/lib/api.ts` does JSON parsing and error throw.

`RunStore` is the slightly fatter one because Run is the bucket with the
most domain verbs:

```ts
runStore.recent(workspace, limit)
runStore.active()
runStore.launch(workspace, spec)
runStore.cancel(runId)
runStore.notes(runId)              // → RunNotes
runStore.updateNotes(runId, partial)
```

## Adding a new bucket

The discipline is the same on both sides:

1. **Backend module** under `packages/observe/src/observe/<kind>s.py`:
   dataclass + `<Kind>Store` class implementing the five Protocol
   methods. Atomic write (write-temp + `os.replace`); `_safe_slug` for
   ids; on-disk-order listing.
2. **Routes** in `dashboard/api.py`. Workspace-scoped routes hang off
   `/api/workspaces/{w}/<kinds>`; runtime verbs off `/api/runs/{id}/...`.
3. **Frontend store** under `web/src/lib/assets/<Kind>Store.ts` with
   the matching method names. Singleton export.
4. **Tests** under `tests/observe/test_<kinds>.py` and
   `web/tests/assets/<Kind>Store.test.ts`.
5. **UI** — wire into the Library tab if user-visible; into the Inspector
   if a focused-asset detail surface is needed.

If you find yourself writing more than ~30 lines per side, the bucket
probably has hidden complexity worth questioning — or you're solving a
non-bucket problem (a derived view, a cache layer, a per-event detail).

## Buckets we deliberately don't have (yet)

These are tempting but the discipline warns us off until two surfaces
would consume them:

- **Datasets** — collections of starting facelets to evaluate against.
  Lands when sweep-evaluation does.
- **Evaluators** — code that scores a run (`is_solved`,
  `optimal_minus_actual`, custom). Lands when judges/critics ship.
- **Reports** — saved curated views (W&B-style). Defer until volume
  justifies.
- **Annotations** (event-scoped) — separate from Run notes, which are
  run-scoped. Lands when there's a need to attach commentary to a
  specific event.
- **Tags** as their own bucket — currently a string array on each
  asset. Promote only when cross-bucket tag queries appear.

## The naming rule

When tempted to add a kind, audit:

1. Is it referenced by another bucket? (yes → asset)
2. Is it user-edited? (yes → asset; no → maybe field)
3. Does it have a lifecycle independent of its parent? (yes → asset)
4. Would two surfaces query it? (yes → asset)

≥2 yeses → it's a bucket. Otherwise it's a field on the closest
existing bucket, or a sidecar (like Run notes) if it needs its own
mutability cadence but is 1:1 with a parent.

## Soft delete (deferred)

Today `delete` is hard delete. Soft-delete (move to `<bucket>/_archive/`
or set a `_deleted_ns` field) is the planned idiom but not yet wired.
The hand-wave is fine while we're at single-user scale; it becomes
load-bearing the first time someone wants to undo, or wants a list view
that hides retired items without scrubbing them off disk.
