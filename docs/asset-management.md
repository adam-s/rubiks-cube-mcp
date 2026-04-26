# Asset management — the unified bucket model

Every persistent thing in this system is an *asset*: prompts, agents, runs, sessions, projects, models. Today their CRUD is ad-hoc — different URL shapes, different storage idioms, different verbs. This doc makes the abstraction explicit so new buckets (datasets, evaluators, reports, sweeps, traces, fixtures) drop in without bespoke wiring.

Reads alongside [data-inventory.md](data-inventory.md) (schemas) and [dashboard-wireframes.md](dashboard-wireframes.md) (UI surfaces).

## The buckets we have today

| Bucket | Scope | Mutability | Has versions | Storage |
| --- | --- | --- | --- | --- |
| **Project** | top-level | created on first write; never updated | n | dir on disk |
| **Session** | project-scoped | append-only; auto-created per launch | n | dir + `session.meta.json` |
| **Run** | session-scoped | append-only JSONL; *cancellable* | n | one `*.jsonl` file |
| **Prompt** | project-scoped | versioned; new body → new version | **yes** | `prompts/<id>.json` |
| **Agent** | project-scoped | mutable (PUT) | n (yet) | `agents/<id>.json` |
| **Model** | global | read-only (external pricing/capabilities) | n | `packages/observe/data/models.yaml` |

Each bucket is currently spelled differently in the API:

```text
GET  /api/projects                                                ← Projects
GET  /api/projects/{p}/sessions                                   ← Sessions
GET  /api/projects/{p}/sessions/{sid}/runs                        ← Runs (read)
POST /api/projects/{p}/runs                                       ← Runs (create)
POST /api/runs/{id}/cancel                                        ← Runs (cancel)
GET  /api/runs/active                                             ← Runs (filtered)
GET  /api/projects/{p}/runs/recent                                ← Runs (filtered)
GET  /api/projects/{p}/prompts                                    ← Prompts
GET  /api/projects/{p}/prompts/{id}
POST /api/projects/{p}/prompts                                    ← create OR new version
GET  /api/projects/{p}/agents
POST /api/projects/{p}/agents
PUT  /api/projects/{p}/agents/{id}
GET  /api/models                                                  ← Models
```

Inconsistencies worth resolving:

1. **Runs** live under `sessions/{sid}/` for read but at `projects/{p}/runs` for create — fine pragmatically but make the divergence explicit.
2. **Prompts** overload POST to mean both *create new* and *new version* — by `id` presence. Document this in the contract; don't add a special endpoint for it.
3. **Models** are global, not per-project — they're library data, not user content. They stay outside the per-project namespace.
4. **No DELETE anywhere yet.** Soft-delete (move to `<bucket>/_archive/`) is the pattern we should land before we accumulate clutter.

## The contract

### Backend — `AssetStore[T]` protocol

A small typed Protocol. Every bucket implements it; specific verbs that don't apply raise `NotImplementedError`. (Yes, this means clients have to know which buckets are mutable — but the alternative is fake-implementing CRUD on read-only data.)

```py
from typing import Protocol, TypeVar
T = TypeVar("T")

class AssetStore(Protocol[T]):
    kind: str                                # "prompt" | "agent" | …
    scope: Literal["global", "project", "session"]

    def list(self, *, project: str | None = None,
             session: str | None = None,
             limit: int | None = None) -> list[T]: ...
    def get(self, id: str, *, project: str | None = None,
            session: str | None = None) -> T: ...
    def create(self, payload: dict, *, project: str | None = None) -> T: ...
    def update(self, id: str, payload: dict, *, project: str | None = None) -> T: ...
    def delete(self, id: str, *, project: str | None = None,
               soft: bool = True) -> None: ...

    # Optional, only on versioned buckets (Prompt today; potentially Agent later).
    def versions(self, id: str, *, project: str | None = None) -> list[T]: ...
    def new_version(self, id: str, payload: dict, *, project: str | None = None) -> T: ...
```

Per-bucket adapters (already exist for some; codify the rest):

| Bucket | Module | Implements |
| --- | --- | --- |
| Prompt | `packages/observe/src/observe/prompts.py` | `list, get, create, new_version, versions, delete` |
| Agent | `packages/observe/src/observe/agents.py` | `list, get, create, update, delete` |
| Run | `packages/observe/src/observe/runs.py` *(new — extracted from `reader.py`)* | `list (recent), get (events), create (via dashboard.control), cancel, delete` |
| Session | `packages/observe/src/observe/sessions.py` *(new)* | `list, get, delete` |
| Project | `packages/observe/src/observe/projects.py` *(new — wraps `list_projects`)* | `list, get, delete` |
| Model | `packages/observe/src/observe/models.py` | `list, get` only (`scope="global"`, immutable) |

Soft-delete: `delete(id, soft=True)` moves the file to `<bucket>/_archive/<id>.json` (or a `_deleted_ns` field on JSONL meta). Hard-delete only when explicitly asked. Lists exclude archived by default.

### API surface — uniform routes

Generalize the URL shape:

```text
GET    /api/projects/{p}/{kind}                          # list
GET    /api/projects/{p}/{kind}/{id}                     # get
POST   /api/projects/{p}/{kind}                          # create  (or new version, see "id-in-body" rule)
PUT    /api/projects/{p}/{kind}/{id}                     # update
DELETE /api/projects/{p}/{kind}/{id}?soft=true           # archive

GET    /api/projects/{p}/{kind}/{id}/versions            # versioned only
POST   /api/projects/{p}/{kind}/{id}/versions            # new version
```

Where `{kind}` ∈ `{ "prompts", "agents", "sessions", "runs" }`. **Models** stay global at `/api/models`. **Projects** stay at `/api/projects`.

Existing endpoints keep working. New endpoints follow the pattern. Once the dashboard moves over, the inconsistent ones (e.g. `/api/runs/{id}/cancel`) become aliases or get retired.

Cancel is special: it's a verb, not CRUD. Encode as `POST /api/projects/{p}/runs/{id}:cancel` (Google-style "custom method") rather than a top-level `/api/runs/{id}/cancel`. Keep the current alias for one cycle to avoid breaking the frontend mid-migration.

### Frontend — `AssetDescriptor<T>`

One file per bucket; mostly data, no logic.

```ts
// web/src/lib/assets/<kind>.ts
export const PromptAssetDescriptor: AssetDescriptor<Prompt> = {
  kind: "prompt",
  scope: "project",
  pluralLabel: "Prompts",
  list:    (proj) => listPrompts(proj),
  get:     (proj, id) => getPrompt(proj, id),
  create:  (proj, body) => createOrVersionPrompt(proj, body),
  update:  null,
  delete:  null,                                    // not implemented yet
  rowComponent: PromptRow,                          // sidebar list row
  inspectorComponent: PromptInspector,              // right-pane detail
  newDialog: NewPromptDialog,
  icon: FileText,
};
```

`AssetDescriptor<T>` types are union-typed enough that the Library list can render *any* bucket from one component:

```svelte
<!-- web/src/lib/components/library/AssetList.svelte -->
<script lang="ts">
  let { descriptor } = $props<{ descriptor: AssetDescriptor<any> }>();
  let items = $state<any[]>([]);
  $effect(async () => { items = await descriptor.list(ui.selectedProjectId); });
</script>
{#each items as item}
  <descriptor.rowComponent {item} onClick={() => ui.focused = { kind: descriptor.kind, id: item.id }} />
{/each}
```

The Inspector's switch becomes data-driven: `descriptors[ui.focused.kind].inspectorComponent`.

### What this gives us

- **Adding a new bucket = ~3 files**: `observe/<kind>s.py` (storage), `web/src/lib/assets/<kind>.ts` (descriptor), `<Kind>Inspector.svelte` (detail view). No new sidebar wiring, no new launcher special-cases.
- **The Library tab becomes a tab strip over `AssetList` instances** — Prompts, Agents, plus any future bucket. One generic component.
- **Sweeps, datasets, evaluators, reports** all slot in without churn when we get there.
- **Soft-delete is the default deletion semantics**, with an `_archive/` view discoverable but quiet.

## Concrete next steps

Three small refactors to land before any UI surface gets built on top:

1. **Define `AssetStore` Protocol** in `packages/observe/src/observe/assets.py`. No behavior change — types only. Existing modules already match the shape; add the `kind` and `scope` class attributes.
2. **Extract `runs.py`, `sessions.py`, `projects.py`** as thin wrappers around `reader.py` so each bucket has a single home, rather than `reader.py` being the dumping ground.
3. **Add `delete(soft=True)` to Prompts and Agents** and the `:cancel` alias for runs. Document the soft-delete idiom. No DELETE on Models, Sessions (auto-managed), or Projects (auto-managed) yet — those are deliberately read-only or owned-by-state.

Frontend (after backend lands):

4. **Define `AssetDescriptor<T>` type and the Prompt/Agent descriptors.** Refactor today's Library tab to consume them.
5. **Add Run + Session + Project descriptors** so the Library tab can show *all* assets, not just Prompts and Agents. Sidebar's Runs tab keeps its current rich custom view; Library tab gets the simple list.

## Buckets we deliberately don't have (yet)

These are tempting but the abstraction warns us off until we have a use case:

- **Datasets** — collections of starting facelets to evaluate against. Useful when sweep-evaluation lands.
- **Evaluators** — code that scores a run (`is_solved`, `optimal_minus_actual`, custom). Useful when judges/critics ship.
- **Reports** — saved curated views (W&B-style). Defer until volume justifies.
- **Annotations** — user notes attached to events / time ranges. Cheap to add when the time-locked panes ship.
- **Tags** — free-form labels across buckets. Add only when people ask for it; don't pre-build.

The discipline: **don't add a bucket until at least two surfaces would consume it.** A bucket-of-one is just a field on its parent.

## The naming rule

When tempted to add a kind, audit:

1. Is it referenced by another bucket? (yes → asset)
2. Is it user-edited? (yes → asset; no → maybe field)
3. Does it have a lifecycle independent of its parent? (yes → asset)
4. Would two surfaces query it? (yes → asset)

≥2 yeses → it's a bucket. Add a descriptor. Otherwise it's a field on the closest existing bucket.
