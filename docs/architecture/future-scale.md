# Future Scale

When the MVP outgrows itself, here's what to add — and what to read from peers
who already solved each problem. Add at the trigger, not before. Each layer
has a single owning package; widening the surface always means a new package
or a new top-level dir, never bloat in an existing one.

## Triggers

| Signal                                          | Layer to add                              | Owning package | Closest peer to study        |
|-------------------------------------------------|-------------------------------------------|----------------|------------------------------|
| > 1 client emits spans                          | OTel/OTLP ingest                          | new `ingest`   | OpenLLMetry, Phoenix         |
| Runs > 1000 OR cross-run analytics              | SQLite-backed read layer                  | observe        | Phoenix (sqlite)             |
| Cross-run aggregations dominate query time      | Columnar store (DuckDB or ClickHouse)     | new `analytics`| Langfuse (clickhouse)        |
| Multiple users / concurrent writers             | Postgres + auth                           | dashboard      | Langfuse                     |
| Comparison studies (provider × prompt)          | First-class `experiment` + `prompt` tables| observe        | promptfoo, Langfuse          |
| Shipping the MCP server to others               | Registry publish, semver, MCP Inspector CI| mcp_server     | modelcontextprotocol/servers |
| Adding a TypeScript SDK                         | `js/packages/*` (pnpm workspace, separate)| —              | Phoenix                      |
| Adversarial / red-team workflow needed          | `.claude/skills/` for `red-team-*`        | —              | (sibling project hnswered)   |

Don't add a layer because the table mentions it. Add it when the signal
fires; otherwise you're paying carrying cost on infrastructure for problems
you don't have.

## Peers worth knowing

| Project                       | What they nail                                                                                                                           | What we'd avoid copying                                                                                       |
|-------------------------------|------------------------------------------------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------|
| Phoenix (Arize-ai/phoenix)    | OTel-native ingest, multi-language SDKs, Python+JS monorepo split (`src/phoenix/`, `app/`, `js/packages/`)                               | Their span schema is large; resist until needed                                                               |
| Langfuse                      | ClickHouse for analytics, prompt versioning as first-class entity, polished UI                                                           | TS-heavy; their Python SDK is a thin client                                                                   |
| OpenLLMetry (traceloop)       | Provider-side instrumentation library set; the easiest way to get spans out of Anthropic/OpenAI/LangChain SDKs                           | Library-only; not a destination                                                                               |
| agents-observe (simple10)     | Hierarchy (Project → Session → Agent → Event), live event stream, hooks-based ingest from Claude Code                                    | Claude-Code-specific schema (HookName, PreToolUse, etc.); we kept the hierarchy and dropped the hooks coupling|
| modelcontextprotocol/servers  | Reference MCP server patterns; tool description style, error shape, resource modeling                                                    | Each server is small/specific — we don't need their breadth                                                   |

## Future library shopping list

When a layer trigger fires, here's the library already vetted. Don't re-evaluate.

| Layer                 | Library                                                                            | Why this one                                                |
|-----------------------|------------------------------------------------------------------------------------|-------------------------------------------------------------|
| OTLP ingest           | `opentelemetry-proto` (decode) + FastAPI route                                     | No maintained Python OTLP receiver exists — DIY ~100 LOC    |
| SQLite read layer     | stdlib `sqlite3`                                                                   | Drop SQLAlchemy unless we hit Postgres                      |
| Migrations            | `alembic` (only if we use SQLAlchemy) OR a hand-rolled `schema.sql` + version table| Don't add migrations until schema actually changes in flight|
| Columnar              | `duckdb` first (zero-config), `clickhouse-connect` if we outgrow it                | DuckDB reads JSONL directly; no ingest step                 |
| Postgres              | `asyncpg` + `sqlalchemy[asyncio]` if we want ORM, otherwise raw asyncpg            |                                                             |
| Provider SDKs         | `anthropic`, `openai` — both first-party                                           |                                                             |
| Red-team              | `mutmut` (mutation), `pytest-snapshot` already in dev deps                         |                                                             |
| Boundary enforcement  | `import-linter` (only when packages > 5 OR > 1 dev)                                | We deleted it; this is when to bring it back                |

## Architecture notes (for the curious)

The earlier `architecture.md` proposed a much larger system (8 Python packages, OTel ingest, SvelteKit dashboard, experiment/prompt entities, red-team subagents). It was a *target*, not a plan. We rolled it back to MVP after recognizing the over-engineering. None of those decisions are wrong for a future system — they're wrong for *this* moment. When a trigger above fires, revisit and design the layer fresh; don't copy the old proposal verbatim.
