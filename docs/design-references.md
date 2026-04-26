# Design references — what dashboards we steal from

A reference grid for thinking about this project's UI and architecture. We sit at the intersection of distributed tracing, ML experiment tracking, animation timelines, and game-replay viewers. Use this when reaching for prior art on a new feature — pick the closest analogue, lift the pattern, don't reinvent.

## What we are (re-frame)

| Our concept | What it really is |
|---|---|
| **Project** | Workspace |
| **Session** | A logical group of runs (currently auto-created per CLI invocation) |
| **Run** | A single agent attempt — has a *trace* (events) and a *track* (frames) |
| **Frame** | A cube-state snapshot at a moment in time (the filmstrip) |
| **Event** | A span in a trace (`tool_call`, `model_response`, …) |
| **Tool** | A scene operator on the world |
| **Prompt** | The script handed to the agent |
| **Provider / Model / Config** | The actor + its tuning |

What's special about us vs a generic logs/metrics dashboard: we have a **deterministic world** (the cube engine). We can replay, diff, and visualize any run frame-by-frame. That makes us closer kin to game playthrough analysis or rerun.io than to Datadog.

## Reference systems

| # | System | Domain |
|---|---|---|
| 1 | Figma | Vector design, multiplayer canvas |
| 2 | After Effects / Lottie / Houdini | Animation timelines |
| 3 | Unity / Unreal / Roblox Studio | Game world builders |
| 4 | Linear / Jira / Notion | Project / task management |
| 5 | Weights & Biases / MLflow / Neptune | ML experiment tracking |
| 6 | Grafana / Honeycomb / Datadog | Observability / tracing |
| 7 | Jupyter / Observable / Hex | Notebook REPLs |
| 8 | GitHub Actions / CircleCI / Buildkite | CI matrix builds |
| 9 | Ableton / Logic / Reaper | DAW (multi-track) |
| 10 | rerun.io | Robotics / RL playback |
| 11 | Storybook | Component galleries with controls |
| 12 | Optimizely / GrowthBook | A/B testing platforms |
| 13 | Postman / Hoppscotch | Saved request collections + diffs |

## The grid

| | Projects / scope | Runs / instances | Observability / timeline | Diffs / comparison | Prompts / assets / configs | Worth stealing |
|---|---|---|---|---|---|---|
| **Figma** | Files in teams; pages within a file; frames within a page | n/a (canvas, not runs) | Version history + named saves; multiplayer presence | Branch + merge with visual diff; component variants | Components are first-class; instances inherit; library publishing | **Branchable prompts**; **named save points**; **inline comments anchored to frames** |
| **After Effects** | Project file → compositions → layers; nested precomps | n/a (compositions render) | Timeline with keyframes; easing curves | Pre-comp diff via versions | Asset library (footage, comps); presets | **Easing / interpolation between frames**; **scrubber** with playback speed; **layer stacks** as visual compositors |
| **Unity / Unreal** | Scene hierarchy under a project; prefabs as reusable | Play mode = a run; pause / step | Console + Profiler; Frame Debugger steps every draw call | Prefab variants; scene diffs in source control | Asset browser; prefabs are templated entities | **Play / Pause / Step controls**; **Inspector** for the focused entity; **prefabs** = reusable run-specs |
| **Linear** | Workspaces → teams → projects → issues | Issues with status pipelines | Activity feed + threaded comments; "inbox" | n/a (no replay) | Templates; cycles; saved views (filters as URLs) | **Triage / Inbox view**; **Cmd-K** everywhere; **saved filter views as first-class URLs**; **status pipelines**, not free-form |
| **W&B / MLflow** | Workspace → project → group → runs | First-class; status; tags; charts inline | Live metric streams; system metrics | Multi-run overlay charts; parallel-coordinates plot for hyperparams; report builder | Hyperparameter dicts; artifact lineage; sweeps | **Multi-run overlay**; **parallel-coordinates** for sweeping over (model × turns × budget); **artifacts** with provenance; **reports** as shareable curated views |
| **Honeycomb / Grafana** | Datasets / dashboards | Trace = our run | Span tree; flame graph; live tail with BubbleUp / heatmap | Compare two traces side-by-side; baseline vs canary | Saved queries; "boards" (collections) | **Span tree visualization** for the run trace; **live-tail on a query**; **BubbleUp**: highlight what's anomalous about this run vs the population |
| **Jupyter / Observable** | Notebooks; folders | A run is a notebook execution | Cells with outputs (text, plot, table) interleaved | Forking a notebook; cell-level diffs | Cells as reusable; Observable's reactive DAG | **Inline rich outputs** per event (the cube net is already this); **fork a notebook** = clone a run config; **reactive recompute** = re-run on prompt edit |
| **GitHub Actions** | Repos → workflows → runs | Job matrices (`{model: [haiku, gpt-4o-mini], seed: [1..5]}`) | Step logs streaming; live status | Re-run failed jobs; compare two workflow runs | Workflow YAML; reusable workflows | **Matrix runs** (the natural Tier-4 representation); **re-run failed only**; **artifacts** attached per run |
| **Ableton / DAW** | Live set → tracks → clips | Each track = a parallel run; clips = segments | Multi-track timeline; transport controls | Solo / mute; A/B compare via "comparison browser" | Sample library; clip slots; sends/buses | **Multi-track timeline** for parallel runs; **solo / mute** for focusing; **session view** (clips as a launcher grid) |
| **rerun.io** | Recording → entities | Recording playback | Time-synced multi-modal: video + plots + 3D + text | Two recordings side-by-side at the same timestep | Logged primitives by type | **Time-locked multi-pane**: scrubber drives cube net + event stream + filmstrip together; **arbitrary log primitives** without UI changes |
| **Storybook** | Hierarchical story tree | Each story = a config snapshot | n/a (static) | Multiple story variants displayed together | "Controls" panel: live-edit args; addon "knobs" | **Live "Controls" panel** to tweak prompt / config and re-run; **Args table** as the canonical config |
| **Optimizely / GrowthBook** | Experiment → variants | Variants are parallel runs | Lift charts; SRM checks | Significance; CUPED; uplift | Feature flags; metric definitions | **Variant** as the unit; **statistical lift** between providers / models / prompts |
| **Postman** | Workspaces → collections → requests | Each invocation logged with response | Run history per request | Diff response bodies between runs | **Saved requests with variables** = saved prompts with variables | **Prompts as a first-class library** with templating; **collection runner** = sweep |

## Concept inventory (ranked by fit)

These are patterns we can lift, ranked by how naturally they map onto what we already have. Not all should ship — pick a coherent subset.

### Tier A — high alignment, low cost, big win

1. **Run-as-trace, with a span tree** *(Honeycomb)*. Our event stream is already a trace; a collapsible span tree (`model_response` → `tool_call`s under it) is the natural shape, not a flat list.
2. **Time-locked multi-pane** *(rerun.io)*. One scrubber drives CubeNet + EventStream + filmstrip in lockstep. Click a frame → all panes jump. Click an event → frame + timeline align. We already have CubeNet, TimeRegister, and EventStream — they need a shared "current_t" channel.
3. **Multi-run overlay / matrix** *(W&B + GitHub Actions)*. Two or more runs visible together: their event streams stacked, their filmstrips aligned by step index, a shared distance-over-time chart. Tier 4 of the control plane is exactly this — design the UI for it as a first-class mode, not a side feature.
4. **Saved filter views as URLs** *(Linear)*. Sidebar filter chips serialize to the URL; named saved views ("OpenAI failures last 24h") become bookmarks. Cheap given we already drive UI state from URL params.
5. **Re-run / clone with a controls panel** *(Storybook + Postman)*. A right-side "Controls" drawer shows the run's config (provider/model/prompt/turns/budget). Edit any field → "Run" relaunches. Promotes prompt / config to first-class instead of buried in `run_meta`.

### Tier B — high alignment, more work, structural

6. **Prompts as a first-class library** *(Postman + Figma components)*. Today a prompt is a string in `RunConfig.prompt` or a file path. Promote: `Prompt { id, name, body, variables, version }` stored alongside runs. Each run references a prompt by `(id, version)`. Suddenly: prompt diffs across runs become trivial; "which version of this prompt solved best?" is a sortable list; we get **prompt lineage**.
7. **Sweeps / matrix runs** *(W&B sweeps + GitHub matrix builds)*. UI: pick axes (`model: [haiku, gpt-4o-mini]`, `seed: [1..5]`), preview the cartesian product, "Run all 10". Result page = grid of mini event-streams + a leaderboard sorted by `is_solved` rate. The "prompt orchestrator" use case made concrete.
8. **Diff view between two runs** *(Postman + Figma branches)*. Pick two runs (same prompt, different model OR same config, different seed). Side-by-side: their first-divergence point in the trace, where their facelets first differ, where one used hint vs not. Frame-by-frame visual diff is feasible because we have the cube engine.
9. **Status pipelines for runs, not just an end-state** *(Linear)*. A run isn't just `solved | abandoned | error`. It has phases: *queued → scrambling → reasoning → applying → solved / abandoned*. Surface those phases in the run row so a glance tells you "what is this agent doing right now".
10. **Inspector pattern** *(Unity / Unreal)*. A persistent right-pane "Inspector" reflecting whatever is selected (run, event, frame, tool_call, prompt). Replaces ad-hoc expanded rows. Selection state is unified.

### Tier C — interesting, more speculative

11. **Branchable prompts with merge** *(Figma branches)*. Edit a prompt → it forks; runs against the fork accumulate; "merge to main" promotes the prompt. Heavy infrastructure; high payoff if prompt iteration becomes the core workflow.
12. **Easing / interpolation between frames** *(After Effects)*. Currently frames jump cube-state to cube-state. Animate the move sequence between two frames at, say, 0.5s/move so the user sees the cube being solved, not just the endpoints. Pure UI, big perceived value.
13. **BubbleUp-style anomaly highlighting** *(Honeycomb)*. Given the population of "all runs of prompt X with model Y", highlight what's unusual about this one (took 3× more turns; spent 2× more; used hint). Requires aggregation queries we don't have yet but are cheap to add.
14. **Cmd-K everywhere** *(Linear)*. One palette: switch project, jump to run, launch new run, open a prompt, run a sweep. Replaces most navigation chrome.
15. **Live-tail on a saved query** *(Honeycomb)*. "Show me failing claude-haiku runs as they happen across all projects." A subscription, not a pull.
16. **Reports / pinned dashboards** *(W&B reports)*. A composable mini-dashboard you can pin: "Solve rate by model, last week" + the three most recent solved runs as embedded cards. Useful once the data volume warrants curation.
17. **Multiplayer presence** *(Figma)*. Probably overkill for a local-first tool, but if this ever becomes shared, the cursor / "who's watching this run" presence is cheap and valuable.

## Suggested coherent subsets

If we want a tight, opinionated direction rather than a kitchen-sink list, three bundles cover the most ground per unit of work and reinforce each other:

- **Bundle 1 — rerun-style playback**: A.1 (span tree) + A.2 (time-locked panes) + A.3 (multi-run overlay). Turns the dashboard into rerun.io-for-cube-agents.
- **Bundle 2 — W&B-style experimentation**: B.6 (prompts as first-class) + B.7 (sweeps). Turns it into W&B-for-prompts.
- **Bundle 3 — connective tissue**: B.10 (Inspector). Makes the rest navigable.

Everything else is incremental polish on top of that foundation.
