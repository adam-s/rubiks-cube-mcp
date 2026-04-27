# Polyglot Monorepo Patterns: Where Does the JS Frontend Live?

> **STATUS: research, advisory.** Survey of how mature public Python+JS monorepos lay out their frontend relative to their Python packages. Goal: pick a layout for `rubiks-cube-mcp` that survives growth into `harness/` providers and a future Go binary.

---

## 1. The question

We have 5 Python packages under `packages/` (uv workspace) and a SvelteKit app at `web/` at the repo root. The dashboard Python package consumes `web/build/` static output. uv workspaces only see Python; npm/pnpm only sees Node. Two candidate layouts: **(A)** keep `packages/` (Python) and `web/` (Node) as siblings at root, separated by language, or **(B)** push `web/` under `packages/web/` for org symmetry and let uv silently ignore it. The question: what do mature polyglot repos actually do, and why?

---

## 2. What major projects do

### 2a. Python backend + JS/TS frontend (direct peers)

| Project | Python lives | JS lives | Notes |
|---|---|---|---|
| **Arize-ai/phoenix** | `src/phoenix/` (single pkg) + `packages/{phoenix-client,phoenix-evals,phoenix-otel}` | `app/` at root (own `pnpm-workspace.yaml`) **and** `js/packages/*` for published JS SDKs | Two separate JS trees: `app/` is the dashboard the Python server serves; `js/` is published TS SDKs. Python `packages/` and JS `js/packages/` are sibling, never mixed. https://github.com/Arize-ai/phoenix |
| **Apache Superset** | `superset/` (Flask app) | `superset-frontend/` at root | Top-level by language with explicit name prefix. Also `superset-websocket/`, `superset-embedded-sdk/`, `superset-extensions-cli/` as sibling top-level dirs. https://github.com/apache/superset |
| **getsentry/sentry** | `src/sentry/` | `static/app/`, `static/gsApp/`, `static/gsAdmin/` | Frontend is `static/` at root (legacy Django convention). Single root `package.json` + `pnpm-lock.yaml`. https://github.com/getsentry/sentry |
| **PostHog/posthog** | `posthog/`, `products/`, `ee/`, `rust/` | `frontend/` at root + `packages/*` (TS libs) + `products/*/frontend` co-located | Mixed. Top-level `frontend/` is the Django-served app; `packages/` is TS-only libs (uv ignores). Has both `pyproject.toml` + `pnpm-workspace.yaml` + `turbo.json` at root. https://github.com/PostHog/posthog |
| **streamlit/streamlit** | `lib/` | `frontend/` at root | Top-level by language. https://github.com/streamlit/streamlit |
| **gradio-app/gradio** | `gradio/` (single pkg), `client/python/` | `js/*` (pnpm workspace), `client/js/` | Top-level `js/` for the workspace; `client/{python,js}/` co-locates client SDKs by language under a feature. https://github.com/gradio-app/gradio |
| **plotly/dash** | `dash/` | `components/`, `@plotly/` | Component packages live under `@plotly/` (npm scope as a directory name). https://github.com/plotly/dash |
| **jupyterlab/jupyterlab** | `jupyterlab/` | `packages/*` (TS, lerna-managed) + `dev_mode/`, `galata/` | Inverted: `packages/` is **TS** (Lerna), Python is the single top-level dir. https://github.com/jupyterlab/jupyterlab |
| **wagtail/wagtail** | `wagtail/` | `client/` at root | Top-level by language. https://github.com/wagtail/wagtail |
| **apache/airflow** | `airflow-core/`, `providers/`, `task-sdk/`, `go-sdk/` | `airflow-core/src/airflow/ui/` (nested) | Frontend is **inside** the Python package it ships with. Each runtime gets its own top-level dir (`airflow-core`, `go-sdk`, etc). https://github.com/apache/airflow |
| **langfuse/langfuse** | n/a (TS-only) | `web/`, `worker/`, `packages/*`, `ee/` | Apps as top-level siblings (`web/`, `worker/`); shared libs in `packages/`. Pure pnpm + turbo. https://github.com/langfuse/langfuse |
| **metabase/metabase** | n/a (Clojure) | `frontend/` at root | Top-level by language; `src/` is Clojure, `frontend/` is TS. https://github.com/metabase/metabase |

### 2b. MCP / agent ecosystem

| Project | Layout |
|---|---|
| **modelcontextprotocol/servers** | Single `src/{everything,fetch,filesystem,git,memory,sequentialthinking,time}/` — each server is a directory; some are TS, some are Python, mixed freely under `src/`. Root `package.json` + `tsconfig.json` for the TS ones; Python ones have their own `pyproject.toml`. https://github.com/modelcontextprotocol/servers |
| **simple10/agents-observe** | `app/{client,server}/` — both are TS (Node). Co-located because the language is uniform. Not directly comparable. |

### 2c. JS-tooling conventions (Turborepo / Nx / pnpm)

- **Turborepo's canonical example** (`apps/` + `packages/`): `apps/web`, `apps/docs` are deployables; `packages/ui`, `packages/eslint-config` are libraries. https://github.com/vercel/turborepo/tree/main/examples/basic
- **Nx**: same `apps/` vs `libs/` split; codified in the CLI generators.
- **pnpm workspaces docs**: no opinion on directory layout — just globs in `pnpm-workspace.yaml`.

### 2d. Tooling guidance found

- **uv workspaces** (Astral docs): "members are Python projects with a `pyproject.toml`." No mention of polyglot. Non-Python siblings are not addressed; they are simply ignored if not globbed in.
- **Astral blog / GitHub discussions** (uv#5295, uv#6935): users routinely keep `web/` outside `packages/` and let `pnpm-workspace.yaml` cover it independently. No tooling-level integration.

---

## 3. Patterns observed

Five distinct patterns emerge:

### Pattern 1 — Top-level by language ("`backend/` + `frontend/`")
Used by: Superset (`superset/` + `superset-frontend/`), Streamlit, Wagtail, Metabase, PostHog (mostly), Sentry (`src/` + `static/`).
Each language gets a root-level dir. uv globs `packages/*`; pnpm globs `frontend` or `web`. The two trees don't overlap.

### Pattern 2 — `apps/` + `packages/` (Turborepo/Nx convention)
Used by: Turborepo examples, Nx examples, langfuse (`web/` + `worker/` + `packages/*`).
Deployables in `apps/`; reusable libraries in `packages/`. Pure JS/TS world — clean when there's one runtime, breaks down when Python enters.

### Pattern 3 — Frontend nested inside the Python package that ships it
Used by: Airflow (`airflow-core/src/airflow/ui/`), and many Python frameworks where the JS bundle is wheel-shipped.
Maximizes coupling clarity (this JS belongs to that wheel) at the cost of frontend devs digging four levels deep.

### Pattern 4 — Two parallel workspaces, both at root
Used by: Phoenix (`packages/` for Python, `js/packages/` for TS), Gradio (`gradio/` + `js/`), Jupyter (Python at root, TS in `packages/`).
Each ecosystem gets its own `packages/`-style dir, prefixed by language. Phoenix is the most explicit: literally a `js/` dir holding a complete pnpm workspace, peer to the Python `packages/`.

### Pattern 5 — Mixed under one dir, language-by-subdir
Used by: modelcontextprotocol/servers (`src/<server>/` mixes Python and TS).
Works only when each subproject is small and self-contained, and there's no shared workspace tooling to confuse.

---

## 4. Tooling fit

| Pattern | uv | pnpm | Turborepo | Nx | Bazel | Make |
|---|---|---|---|---|---|---|
| 1. Top-level by language | clean (`packages/*`) | clean (`frontend`) | works (root config) | works | works | works |
| 2. `apps/` + `packages/` | awkward — `apps/` is JS-coded | native | native | native | works | works |
| 3. Frontend nested in Python pkg | clean | path-deep glob | painful | painful | works | works |
| 4. Parallel `packages/` + `js/packages/` | clean | clean | works | works | works | works |
| 5. Mixed under `src/` | per-project `pyproject.toml` only | per-project `package.json` only | painful | painful | great | works |

Key constraint: **uv workspaces and pnpm workspaces both want `pyproject.toml` / `package.json` at every member root.** They cannot share a directory tree without one ignoring siblings. Patterns 1 and 4 minimize this friction.

---

## 5. Recommendation for this project

**Adopt Pattern 1 (top-level by language). Keep `packages/` Python-only. Keep `web/` at the root.**

That is layout (A) from the framing — and it's what Superset, Streamlit, Wagtail, Metabase, and Sentry all do. Phoenix (our closest peer) does a richer variant of Pattern 4 with `packages/` (Python) plus `js/packages/` (TS), but we don't yet ship JS SDKs, so the simpler form is enough.

Reasoning:

- **60-second contributor read.** A new person opens the repo, sees `packages/` (Python world), `web/` (frontend world), `docs/`, `tests/`. The split is obvious from the directory name. Layout B (`packages/web`) requires reading `pyproject.toml` to discover that one sibling is silently a different language.
- **uv mismatch disappears.** uv globs `packages/*`; everything under it is Python. No ignored member, no surprise. pnpm config in `web/package.json` is self-contained.
- **Scales to `harness/` providers.** When `harness/` arrives, providers that are Python become `packages/harness_<name>/`; a Go binary becomes `harness-go/` or `go/` at root, mirroring Airflow's `go-sdk/` convention. Cross-language providers don't pretend to be in one workspace.
- **Dashboard ↔ `web/build/` coupling unchanged.** The dashboard package reads a path; whether that path is `../../web/build` or `../web/build` is a one-line constant. Coupling lives in the build script, not the directory tree.
- **Future JS SDK upgrade path.** If we ever publish a TS client (mirroring Phoenix's `js/packages/phoenix-client`), promote `web/` into `js/apps/dashboard/` and add `js/packages/<sdk>/` — Pattern 1 graduates cleanly into Pattern 4 without renaming Python packages.

**Proposed:** root layout
```
packages/         # uv workspace, Python only
  cube/
  observe/
  mcp_server/
  dashboard/
  ...
web/              # pnpm/SvelteKit, single app for now
docs/
tests/
pyproject.toml    # uv workspace root
```

**Proposed:** when a second JS thing appears (SDK, electron shell, second dashboard), promote to:
```
packages/         # Python
js/
  pnpm-workspace.yaml
  apps/dashboard/
  packages/sdk/
```
Not before. Premature `js/` is just nesting overhead.

### Anti-patterns to avoid

- **Layout B** (`packages/web/` while uv ignores it): two readers (uv user, pnpm user) form different mental models of the same dir. Bug-prone — someone will eventually add `web/` to `[tool.uv.workspace] members` or a pre-commit hook will iterate "all packages" and break on the JS one. Confirmed not used by any project surveyed.
- **Frontend nested inside one Python package** (Pattern 3): fine when the JS only ever serves that one package, but the dashboard already imports `web/build` as a static asset — it's not exclusive to dashboard, so don't bury it.
- **Mixed under `packages/`** (Pattern 5): only works at MCP-server scale where each project is ~200 LOC. We're already past that.

---

## 6. Open questions

- **Where do shared schemas (Pydantic + TS types generated from them) live?** Phoenix puts the GraphQL schema at root (`schema.graphql`) and generates both sides from it. We may want a `schemas/` or `contracts/` top-level dir; not resolved here.
- **Do we want a root `package.json` for repo-wide JS dev tooling** (prettier, husky)? Sentry, PostHog, Phoenix all do. Adds a second top-level manifest but standardizes formatting across non-`web/` JS-ish files (configs, scripts).
- **Turborepo for build orchestration?** Phoenix doesn't use it; PostHog and langfuse do. With one Python workspace and one JS app, `make` is probably enough until proven otherwise.
- **Where does a future Go `harness/` binary live?** Airflow's `go-sdk/` at root is the precedent, but we should confirm before committing.
