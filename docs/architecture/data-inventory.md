# Data inventory & UI homes

Every datum we collect, where it lives, and the schema that lets us add new models without UI churn. Reads alongside [style-guide.md](../design/style-guide.md) and [dashboard-wireframes.md](../design/dashboard-wireframes.md).

The cube domain is small but our metadata isn't — and the metadata varies per provider/model. Without a contract, the UI grows ad-hoc switches: "if Claude show thinking; if OpenAI show…". Below: the inventory, the schema, and one-line per-field "home" assignments.

---

## 1. Run lifecycle map

```text
run_start ──► [model_turn_start ─► model_response ─► tool_call*]* ─► run_end
                                                     │
                                          [provider_init / provider_summary]
                                          (Claude Code path only)
```

A run is one append-only JSONL; events arrive in time order. Some are *moments* (point in time), some are *spans* (start → end), some carry *continuous metrics* (cost, distance) we sample once per event.

## 2. Run-level metadata (`run_start.meta`)

Every run is identified at the top by these fields. Stable across the run's lifetime — resolution happens at launch and the values are frozen into the JSONL.

| Field | Type | Provenance | Home |
| --- | --- | --- | --- |
| `run_id` / `session_id` / `workspace_id` | string | minted at launch | TopBar breadcrumb · URL |
| `provider` | `"openai" \| "claude_code" \| "fake"` | required | TopBar breadcrumb · RunRow badge · RunInspector |
| `model` | string | required (canonical id) | TopBar · RunRow · RunInspector |
| `prompt_id` | string \| null | optional (control plane) | RunInspector → click-through to Prompt |
| `prompt_version_id` | string \| null | optional | RunInspector ("v3 of 5") |
| `agent_id` | string \| null | optional | RunInspector → click-through to Agent |
| `parent_run_id` | string \| null | optional (orchestrator) | Sidebar tree indent · RunInspector |
| `sweep_id` | string \| null | optional (matrix runs) | Sidebar group header · RunInspector |
| `prompt_name` | string | mirror of `prompts/{id}.name` | RunRow secondary line |
| `seed` | int \| null | from RunConfig | RunInspector |
| `max_turns` | int | from RunConfig | RunInspector |
| `budget_usd` | float \| null | from RunConfig | RunInspector ("$0.0084 / $0.05 cap") |
| `env` | EnvFingerprint | captured at launch (see below) | RunInspector "Reproducibility" group |

### Environment fingerprint (`run_start.meta.env`)

Captured once per run for diagnosability of re-runs. Without this you can't
distinguish "ran the same agent yesterday and today" from "ran the same
agent against a different harness build."

| Field | Source |
| --- | --- |
| `harness_git_sha` | `git rev-parse HEAD` at launch (or `"unknown"` outside a repo) |
| `models_yaml_sha` | sha256 of `packages/observe/data/models.yaml` bytes |
| `mcp_server_version` | `importlib.metadata.version("mcp_server")` |
| `python_version` | `sys.version.split()[0]` |
| `platform` | `<system>-<release>` from `platform.system()` / `release()` |

### Notes sidecar (`<run_id>.notes.json`)

Mutable, written by the user (or future critic agents) — never appended
to the JSONL. Absent file = no notes; UI treats both equivalently.

```ts
{ run_id: string,
  label: string,
  tags: string[],
  score: number | null,           // critic agents will populate later; user-facing read-only for now
  comments: { ts_ns, author, body }[],
  updated_ns: int }
```

**Home**: bottom of RunInspector. Label + tags inline-editable; comment
composer appends; score is read-only display.

## 3. Event schemas (by `kind`)

Each line of the JSONL is `{ts_ns, kind, ...payload}`. The payloads vary. Below is the canonical schema; new kinds get added here first, then plumbed.

### `run_start` (always 1 per run, first line)

```ts
{ kind: "run_start", ts_ns, meta: RunMeta }
```

**Home**: not rendered as an event; *consumed* to populate RunInspector + TopBar.

### `model_turn_start` (OpenAI in-process only)

```ts
{ kind: "model_turn_start", ts_ns, turn: int }
```

**Home**: implicit — defines the start of a turn span. Consumed by TraceTree to nest `model_response` + `tool_call` under it. Not rendered as a row.

### `model_response`

```ts
{ kind: "model_response", ts_ns, turn: int,
  text: string,                  // empty allowed
  thinking?: string,             // model-dependent (see capabilities)
  stop_reason: "tool_use" | "end_turn" | "max_tokens" | "stop_sequence" | string,
  in_tokens: int, out_tokens: int,
  cached_input_tokens?: int,     // model-dependent
  cost_delta_usd: float,
  tool_call_count: int,
  latency_ms: int }
```

**Home**: a **dot on the `model` track** in TimeStrip (one per turn). Click → focuses event → EventInspector shows full text, thinking, token breakdown, latency. The text snippet inlines on the TraceTree row above its child `tool_call`s.

### `tool_call`

```ts
{ kind: "tool_call", ts_ns, ts_end_ns?: int,
  tool: "scramble" | "apply_moves" | "solve_hint" | string,
  args: object,
  result?: object,
  result_state?: string,         // 54-char facelet for our cube
  ok: bool,
  error?: string,
  latency_ms: int }
```

**Home**: a **bar on the `tools` track** in TimeStrip, colored per `tool` name (`--series-*`). Hover tooltip = args summary. Click → EventInspector with full args/result/error. Each `tool_call`'s `result_state` becomes one **frame** in the Filmstrip; the cube net renders that facelet when this event is `currentT`.

### `provider_init` (Claude Code path)

```ts
{ kind: "provider_init", ts_ns, subtype: string, model: string }
```

**Home**: **marker** at t=0 on the marker track. Diagnostic only; doesn't open anything when clicked.

### `provider_summary` (Claude Code path, terminal)

```ts
{ kind: "provider_summary", ts_ns, model: string,
  total_cost_usd: float, num_turns: int,
  in_tokens: int, out_tokens: int }
```

**Home**: consumed (not rendered as an event row) to backfill RunInspector totals on the Claude path.

### `run_end` (always 1 per run, last line)

```ts
{ kind: "run_end", ts_ns, status: RunStatus,
  final_facelet?: string, is_solved?: bool }
```

**Home**: marker at t=N on the marker track + RunInspector status.

### Future event kinds (not collected yet — register here when added)

- `tool_call_retry` — when an agent retries a failed call. Home: dot on the `tools` track in `--status-warn`.
- `cache_hit` — when prompt cache fires. Home: stripe on the cost line in `--accent-soft`.
- `provider_error` — rate limit, network, etc. Home: red marker on the marker track + RunInspector banner.
- `annotation` — user-added note attached to an event or time range. Home: marker track + EventInspector.

## 4. Derived / computed (no separate event)

Computed from the JSONL in `summarize_run`. Surfaced wherever the run is mentioned.

| Derived | Computed from | Home |
| --- | --- | --- |
| `duration_ms` | `run_end.ts_ns - run_start.ts_ns` | RunRow secondary · RunInspector |
| `tokens_in / tokens_out` | sum of `model_response` (or `provider_summary`) | RunInspector |
| `cost_usd` | sum of `cost_delta_usd` (or `provider_summary.total_cost_usd`) | RunRow · RunInspector |
| `n_turns` | max `model_response.turn` (or `provider_summary.num_turns`) | RunRow |
| `tool_call_count` | count of `tool_call` events | RunInspector |
| `tool_call_errors` | count of `tool_call` with `ok=false` | RunInspector |
| `is_solved` | from `run_end.is_solved` | Sidebar status icon · RunRow · RunInspector |
| `final_facelet` | from `run_end.final_facelet` (or last `result_state`) | CubeNet at t=∞ |
| `distance_series` | `[hammingDistance(e.result_state) for e in tool_call]` | DistanceChart line · MetricTrack mini-line |
| `cost_series` | running sum of `cost_delta_usd` | CostChart line (if shown) |

## 5. Per-event metadata (cube-specific)

Cube semantics layered on top of generic events:

| Field | Source | Home |
| --- | --- | --- |
| `facelet` (54-char URFDLB) | `tool_call.result_state`, `run_end.final_facelet` | CubeNet (rendered) |
| `distance` (Hamming to SOLVED) | computed from facelet | DistanceChart · MetricTrack mini-line · RunInspector tag |
| `was_scrambled` | replay (`mutations > 0` and not always SOLVED) | RunInspector validity tag |
| `used_hint` | replay (any `solve_hint` call) | RunInspector tag · `cheated` status |
| `mutations` | replay count | (debug only; RunInspector "Validity" expand) |

## 6. Model descriptor — the per-model interface

Today's gap: gpt-4o-mini emits text but no thinking; opus-4-7 and haiku-4-5 both emit a `thinking` block separate from `text`; o-series and GPT-5 do too. gpt-4o-mini doesn't. Without a descriptor we either render every field on every model (noisy) or hard-code switches everywhere.

### Schema

```yaml
# packages/observe/data/models.yaml — single source of truth
# Both Python (PRICING + capability gates) and TS (UI hints) read this file.
$schema: ./models.schema.json
models:
  - id: gpt-4o-mini                    # canonical wire id
    family: openai
    display_name: "GPT-4o mini"
    aliases: [mini, 4o-mini]           # accepted shorthand on `--model`
    pricing:
      input_per_million_usd: 0.15
      output_per_million_usd: 0.60
      cached_input_per_million_usd: 0.075   # null/omitted = no cache discount
    capabilities:
      text: true                        # emits visible reasoning text
      thinking: false                   # emits a separate `thinking` block
      streaming: true                   # token-by-token (not used yet)
      parallel_tools: true
      structured_output: true           # supports JSON mode
      cache_input: true                 # supports prompt cache
    series_color: --series-6
    notes: "Default for the OpenAI cheap path."

  - id: gpt-5
    family: openai
    display_name: "GPT-5"
    pricing:
      input_per_million_usd: 1.25
      output_per_million_usd: 10.00
      cached_input_per_million_usd: 0.625
    capabilities:
      text: true
      thinking: true                    # o-style reasoning trace
      streaming: true
      parallel_tools: true
      structured_output: true
      cache_input: true
    series_color: --series-7

  - id: claude-haiku-4-5
    family: anthropic
    display_name: "Claude Haiku 4.5"
    aliases: [haiku, haiku-4.5]
    pricing:
      input_per_million_usd: 1.00
      output_per_million_usd: 5.00
      cached_input_per_million_usd: 0.10
    capabilities:
      text: true
      thinking: true
      streaming: true
      parallel_tools: true
      structured_output: false
      cache_input: true
    series_color: --series-4

  - id: claude-opus-4-7
    family: anthropic
    display_name: "Claude Opus 4.7"
    aliases: [opus, opus-4.7]
    pricing:
      input_per_million_usd: 15.00
      output_per_million_usd: 75.00
      cached_input_per_million_usd: 1.50
    capabilities:
      text: true
      thinking: true                    # extended-thinking budget
      streaming: true
      parallel_tools: true
      structured_output: false
      cache_input: true
    series_color: --series-1

  - id: fake
    family: fake
    display_name: "Fake (scripted)"
    pricing:
      input_per_million_usd: 0.0
      output_per_million_usd: 0.0
    capabilities:
      text: false
      thinking: false
      streaming: false
      parallel_tools: true
      structured_output: false
      cache_input: false
    series_color: --text-muted
```

### How the descriptor drives the UI

A `ModelInfo` object loaded once at boot. UI panes consult it via `modelInfo(modelId).capabilities.<cap>` instead of hardcoded switches.

| Capability | When `true` → show … | When `false` → hide / collapse |
| --- | --- | --- |
| `thinking` | "Thinking" sub-pane in EventInspector under model_response, separate from `text`. Track row "thinking" in TimeStrip with grayed-out dots showing per-turn thinking length. | No thinking sub-pane; track row absent. |
| `cache_input` | RunInspector breaks `tokens_in` into `fresh / cached`. Cost-track band shows cache-discounted segments in `--accent-soft`. | Single `tokens_in` line. |
| `streaming` | (future) token-by-token text grows in EventInspector while live. | Whole-turn text appears at once. |
| `parallel_tools` | Multiple tool_call dots can stack on the same turn boundary. | One dot per turn (linearized). |
| `structured_output` | Launcher exposes a "JSON mode" toggle. | Toggle hidden. |

### Backend: PRICING + alias resolution comes from the YAML

```py
# packages/observe/src/observe/models.py
from pathlib import Path
import yaml
_MODELS_YAML = Path(__file__).parent.parent.parent / "data" / "models.yaml"

@cache
def load_models() -> dict[str, ModelInfo]: ...
def resolve_alias(name: str) -> str: ...
def pricing_for(model: str) -> tuple[float, float] | None: ...
def capabilities(model: str) -> Capabilities: ...
```

`harness.budget.PRICING` becomes a derived dict; `__main__._resolve_model` and `_MODEL_ALIASES` collapse into `resolve_alias`. One file to change when a model ships.

### Frontend: same data, served as JSON

The dashboard exposes `GET /api/models` returning the YAML serialized as JSON. The web client caches it in a runed store at boot (`web/src/lib/stores/models.svelte.ts`) and every UI pane that conditionally renders consults `model.capabilities`.

## 7. UI homes — the master assignment

One row per datum. *Primary* = the canonical surface where this lives; *Secondary* = where it also surfaces in compressed form.

| Datum | Primary | Secondary |
| --- | --- | --- |
| **Run identity** (id, workspace, session) | TopBar breadcrumb | URL |
| **Env fingerprint** (git sha, models.yaml sha, versions) | RunInspector "Reproducibility" group | — |
| **Notes** (label, tags, score, comments) | RunInspector "Notes" group | RunRow tag chips (when set) |
| **Provider/model** | RunInspector header | TopBar · RunRow badge |
| **Status** | RunInspector header | Sidebar status icon · RunRow · TopBar dot |
| **Live indicator** | Sidebar pulse dot · TopBar | ActiveRunsStrip |
| **Run-meta provenance** (prompt id, agent id, sweep id, parent) | RunInspector links | Sidebar group header (sweep) · indent (parent) |
| **Started / ended / duration** | RunInspector timestamps | RunRow secondary line |
| **Total cost / tokens** | RunInspector | RunRow · ActiveRunsStrip |
| **n_turns / tool_call_count** | RunInspector | RunRow |
| **Validity tags** (was_scrambled, used_hint, mutations) | RunInspector "Validity" group | — |
| **Error banner** | RunInspector top | EventInspector for the failing event |
| **Per-turn `text`** | EventInspector body (model_response focused) | TraceTree inline snippet |
| **Per-turn `thinking`** | EventInspector "Thinking" sub-pane (when capability=true) | — |
| **Per-turn token breakdown** (in/out/cached) | EventInspector | TraceTree row meta · RunInspector totals |
| **Per-turn `stop_reason`** | EventInspector | TraceTree row meta |
| **Per-turn `latency_ms`** | EventInspector | DistanceChart hover (per event) |
| **Tool args** | EventInspector args block | TraceTree row tooltip |
| **Tool result / result_state** | EventInspector result block | CubeNet (when this event = currentT) |
| **Tool name** | EventInspector header | TraceTree row label · SpanTrack bar color |
| **`facelet`** (per event) | CubeNet | EventInspector · Filmstrip frame |
| **`distance`** (per event) | DistanceChart line · MetricTrack mini-line | EventInspector chip |
| **`cost_delta_usd`** (per event) | CostChart line (when shown) | EventInspector chip · TraceTree row meta |
| **Frames sequence** | Filmstrip | CubeNet (current frame) |
| **Span tree of events** | TraceTree | TimeStrip tracks |
| **Time-locked playhead** | TimeStrip header timecode + Playhead | implicit on every time-locked pane |
| **Workspace range (in/out)** | TimeStrip ruler band | — |
| **Sweep aggregation** | (deferred) ComparisonView grid + leaderboard | Sidebar sweep group header |

## 8. Where new fields go without making a mess

Three rules:

1. **Add the field to the canonical event schema in §3 first.** If it's a new event kind, add a new schema block and assign a Home. PRs that introduce a payload field without updating this doc are rejected.
2. **If it's per-model, gate it on a capability** in `models.yaml` rather than provider-string sniffing. Adding a new capability requires extending §6 and the schema and the UI matrix.
3. **The Home column in §7 is the contract.** Two fields with the same Home need a sub-grouping (collapsible block, tab) before they both live there. Don't mash them in.

## 9. Implementation order (when we get to it)

- (a) Land `models.yaml` + `observe.models` + `GET /api/models` + frontend `models` store. Refactor `PRICING`, `_MODEL_ALIASES`, the OpenAI provider construction. Pure plumbing — no UI changes yet.
- (b) Plumb `thinking` end-to-end on Claude opus / GPT-5 (provider parses the block, runner logs it on `model_response`, EventInspector renders sub-pane only when `capabilities.thinking`).
- (c) Plumb `cached_input_tokens` (provider extracts; pricing math recognizes it; RunInspector splits the tokens_in line).
- (d) Continue with Slice 3 (TimeStrip + dopesheet tracks + DistanceChart) using these schemas — every track now reads from a typed event union, not generic `unknown`.

This doc is the single thing to read before adding any field. Schemas first, plumbing second, UI third.
