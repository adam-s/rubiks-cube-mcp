"""FastAPI JSON API over the workspace/session/run JSONL files."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

import observe
from cube import SOLVED
from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from observe.agents import AgentStore
from observe.paths import _safe_slug
from observe.prompts import PromptStore
from observe.workspaces import (
    WorkspaceStore,  # noqa: F401  — re-exported via dashboard.api for app.py / tests
)

from dashboard.control import FAKE_SCENARIOS, LaunchSpec, RunRegistry, assert_launch_allowed, launch
from dashboard.realtime import Hub
from dashboard.schemas import (
    AgentCreate,
    AgentPatch,
    LaunchRequest,
    LoopStartRequest,
    NotesCommentAppend,
    PromptSave,
    WorkspaceCreate,
    WorkspaceUpdate,
)
from dashboard.schemas.requests import (
    CoachPromptCreate,
    NotesScalarsUpdate,
    TargetPromptCreate,
    UICommand,
)
from dashboard.services import (
    AgentService,
    NotesService,
    PromptService,
    RealtimeService,
    RunService,
    WorkspaceService,
)
from dashboard.services.agents import AgentNotFound, AgentValidationError
from dashboard.services.notes import CommentLimitExceeded, StaleNotes
from dashboard.services.prompts import PromptNotFound, PromptValidationError
from dashboard.services.runs import RunActiveError, RunNotFound
from dashboard.services.workspaces import WorkspaceAlreadyExists, WorkspaceNotFound

router = APIRouter()

hub = Hub()
registry = RunRegistry()
# Backing stores. Phase 4 services wrap these. Today's globals are kept
# because `app.py` and tests import `_workspace_store`; a full DI move
# would force ~30 unrelated edits with no behavior change.
_workspace_store = WorkspaceStore()
_prompt_store = PromptStore()
_agent_store = AgentStore()

# Service instances. Routes go through these; route bodies become 5-line
# adapters. Constructor-injected so tests can substitute repos.
_workspace_service = WorkspaceService(_workspace_store)
_prompt_service = PromptService(_prompt_store)
_agent_service = AgentService(_agent_store)
_notes_service = NotesService()

# Coach + target prompt views — presentation-layer wrappers that filter
# the same PromptService into kind-specific lists with kind-specific
# stats. Storage stays one type; views just slice differently.
from dashboard.services.coach_prompts import CoachPromptView  # noqa: E402
from dashboard.services.target_prompts import TargetPromptView  # noqa: E402

_coach_prompt_view = CoachPromptView(_prompt_service)
_target_prompt_view = TargetPromptView(_prompt_service)
_run_service = RunService()
_realtime_service = RealtimeService(hub)
# Orchestrator service — owns the evolution-loop tasks. The callable
# factory wires the real OpenAI provider; tests substitute via
# `_orchestrator_service.set_callable(...)` if they need a different
# wiring at runtime. Lazily importable: `_make_real_orchestrator_callable`
# pulls in OpenAI deps only when constructed, which keeps app startup
# unaffected when no loops have been started.
from dashboard.services.orchestrator import (  # noqa: E402
    LoopAlreadyExists,
    LoopNotFound,
    OrchestratorService,
    _make_real_orchestrator_callable,
)

_orchestrator_service = OrchestratorService(
    registry=registry,
    realtime=_realtime_service,
    orchestrator_callable=_make_real_orchestrator_callable(),
)


def _validate_slug(value: str, field: str) -> str:
    try:
        return _safe_slug(value)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"invalid {field}: {e}") from e


@router.get("/healthz")
def healthz() -> dict[str, bool]:
    return {"ok": True}


@router.get("/api/models")
def api_list_models() -> list[dict[str, Any]]:
    return [asdict(m) for m in observe.all_models()]


# ---- Debug telemetry ingest -------------------------------------------------
#
# The TS adapter (web/src/lib/debug.ts) batches `log()` lines and posts them
# here. Each entry is already shaped {ts_ns, src:"ts", loc, msg, data, ...}.
# We pass them through observe.debug's internal writer so they land in the
# same JSONL as the Python side, in time order.

_DEBUG_LOG_MAX_BATCH = 256
_DEBUG_LOG_MAX_BODY_BYTES = 256 * 1024


@router.post("/api/_debug/log", dependencies=[Depends(assert_launch_allowed)])
async def api_debug_log(request: Request) -> dict[str, int]:
    if not observe.DEBUG:
        return {"accepted": 0}
    raw = await request.body()
    if len(raw) > _DEBUG_LOG_MAX_BODY_BYTES:
        raise HTTPException(status_code=413, detail="debug log batch too large")
    try:
        body = await request.json()
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"invalid json: {e}") from e
    if not isinstance(body, list):
        raise HTTPException(status_code=400, detail="expected a list of log lines")
    if len(body) > _DEBUG_LOG_MAX_BATCH:
        raise HTTPException(status_code=413, detail="too many lines per batch")
    # Defer import so test isolation that monkeypatches DEBUG works.
    from observe.debug import _write_line

    accepted = 0
    for entry in body:
        if not isinstance(entry, dict):
            continue
        # Trust the client's ts_ns/loc/msg/data; force src to "ts" so the
        # timeline can't be spoofed as a Python-origin line.
        entry["src"] = "ts"
        _write_line(entry)
        accepted += 1
    return {"accepted": accepted}


# ---- Workspaces -------------------------------------------------------------


@router.get("/api/workspaces")
def list_workspaces() -> list[dict[str, Any]]:
    return [WorkspaceService.to_dict(w) for w in _workspace_service.list()]


@router.post("/api/workspaces", dependencies=[Depends(assert_launch_allowed)])
def create_workspace(body: WorkspaceCreate) -> dict[str, Any]:
    _validate_slug(body.id, "workspace id")
    try:
        ws = _workspace_service.create(
            id=body.id,
            name=body.name,
            description=body.description,
            default_provider=body.default_provider,
            default_model=body.default_model,
            default_tool_set=body.default_tool_set,
        )
    except WorkspaceAlreadyExists as e:
        raise HTTPException(
            status_code=409,
            detail=f"workspace already exists: {e}",
        ) from e
    return WorkspaceService.to_dict(ws)


@router.get("/api/workspaces/{workspace}")
def get_workspace(workspace: str) -> dict[str, Any]:
    _validate_slug(workspace, "workspace id")
    try:
        return WorkspaceService.to_dict(_workspace_service.get(workspace))
    except WorkspaceNotFound as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.put("/api/workspaces/{workspace}", dependencies=[Depends(assert_launch_allowed)])
def update_workspace(workspace: str, body: WorkspaceUpdate) -> dict[str, Any]:
    _validate_slug(workspace, "workspace id")
    # `model_fields_set` so we can distinguish "client didn't send field"
    # from "client explicitly sent null to clear it". Service does the merge.
    fields = {k: getattr(body, k) for k in body.model_fields_set}
    try:
        merged = _workspace_service.update(workspace, fields=fields)
    except WorkspaceNotFound as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return WorkspaceService.to_dict(merged)


# Recursive workspace delete: cancels any active runs in the workspace, then
# rmtree's the workspace directory (sessions, runs, prompts, agents,
# workspace.json — everything). Earlier this only unlinked workspace.json and
# left orphan directories on disk; the list endpoint hid them via the
# missing-meta filter, but disk grew unboundedly and re-creating a workspace
# under the same id silently inherited the prior data.
@router.delete(
    "/api/workspaces/{workspace}",
    dependencies=[Depends(assert_launch_allowed)],
)
async def delete_workspace(workspace: str) -> dict[str, Any]:
    _validate_slug(workspace, "workspace id")
    if workspace == "default":
        raise HTTPException(status_code=400, detail="cannot delete default workspace")
    if not _workspace_service.exists(workspace):
        raise HTTPException(status_code=404, detail=f"workspace not found: {workspace}")
    # Cancellation cascade lives in the registry; the workspace store
    # owns the rmtree. This stays a route-level orchestration because
    # the registry is a process-wide singleton and the rmtree must
    # follow the cancel.
    cancelled = await registry.cancel_workspace(workspace)
    counts = _workspace_store.delete(workspace)
    return {"ok": True, "id": workspace, "cancelled_runs": cancelled, "removed": counts}


# ---- Sessions / runs (read) -------------------------------------------------


@router.get("/api/workspaces/{workspace}/sessions")
def list_sessions(workspace: str) -> list[dict[str, Any]]:
    _validate_slug(workspace, "workspace id")
    return observe.list_sessions(workspace)


@router.get("/api/workspaces/{workspace}/sessions/{session_id}/runs")
def list_runs(workspace: str, session_id: str) -> list[dict[str, Any]]:
    _validate_slug(workspace, "workspace id")
    _validate_slug(session_id, "session id")
    return _run_service.list(workspace, session_id)


@router.get("/api/workspaces/{workspace}/sessions/{session_id}/runs/{run_id}")
def get_run(workspace: str, session_id: str, run_id: str) -> dict[str, Any]:
    _validate_slug(workspace, "workspace id")
    _validate_slug(session_id, "session id")
    _validate_slug(run_id, "run id")
    try:
        events = _run_service.get(workspace, session_id, run_id)
    except RunNotFound as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return {"events": events}


@router.get("/api/workspaces/{workspace}/sessions/{session_id}/runs/{run_id}/summary")
def get_run_summary(workspace: str, session_id: str, run_id: str) -> dict[str, Any]:
    _validate_slug(workspace, "workspace id")
    _validate_slug(session_id, "session id")
    _validate_slug(run_id, "run id")
    try:
        return _run_service.summary(workspace, session_id, run_id)
    except RunNotFound as e:
        # Launch→focus race: POST /runs returns the run_id before
        # _drive has written the run_start event to JSONL, so the
        # wizard's "set focus on launch" flow polls /summary while the
        # file legitimately doesn't exist yet (~30–500ms). Pre-fix the
        # endpoint returned 404 on every poll, which the browser
        # logged as `console.error` regardless of how the JS handled
        # it. The frontend already has a 4-retry self-heal that
        # eventually succeeds, but the 3 red lines that lit up
        # DevTools made every successful launch look broken.
        #
        # When the run is in the in-memory registry, it's a real run
        # that just hasn't flushed yet — return a stub summary with
        # `status: "starting"` so the inspector renders a clean
        # warming-up state and the next poll lands on the real
        # summary. The genuine stale-URL case (no run JSONL, no
        # registry entry) still 404s, so RunInspector's stale-URL
        # self-heal still fires.
        handle = registry.get(run_id)
        if handle is not None and handle.workspace == workspace and handle.session_id == session_id:
            return {
                "run_id": run_id,
                "workspace": workspace,
                "session_id": session_id,
                "status": "starting",
                "is_solved": False,
                "final_facelet": None,
                "turns": 0,
                "tokens_in": 0,
                "tokens_out": 0,
                "cost_usd": 0.0,
                "tool_call_count": 0,
                "tool_call_errors": 0,
                "started_ns": handle.started_ns,
                "ended_ns": None,
                "duration_ms": None,
                "model": handle.meta.get("model") if handle.meta else None,
                "provider": handle.meta.get("provider") if handle.meta else None,
                "prompt_id": handle.meta.get("prompt_id") if handle.meta else None,
                "prompt_version_id": handle.meta.get("prompt_version_id") if handle.meta else None,
                "agent_id": handle.meta.get("agent_id") if handle.meta else None,
                "parent_run_id": handle.parent_run_id,
                "sweep_id": handle.sweep_id,
            }
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.get("/api/workspaces/{workspace}/sessions/{session_id}/runs/{run_id}/state")
def get_run_state(workspace: str, session_id: str, run_id: str) -> dict[str, str]:
    _validate_slug(workspace, "workspace id")
    _validate_slug(session_id, "session id")
    _validate_slug(run_id, "run id")
    try:
        events = observe.read_events(workspace, session_id, run_id)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    facelet = SOLVED.facelet
    for e in events:
        if isinstance(e.get("result_state"), str):
            facelet = e["result_state"]
    return {"facelet": facelet}


# Run delete unlinks both the JSONL and the sibling notes sidecar (if present).
# The empty session dir is left in place on purpose — other runs may live there.
@router.delete(
    "/api/workspaces/{workspace}/sessions/{session_id}/runs/{run_id}",
    dependencies=[Depends(assert_launch_allowed)],
)
def delete_run(workspace: str, session_id: str, run_id: str) -> dict[str, Any]:
    _validate_slug(workspace, "workspace id")
    _validate_slug(session_id, "session id")
    _validate_slug(run_id, "run id")
    try:
        _run_service.delete(
            workspace,
            session_id,
            run_id,
            is_active=registry.get(run_id) is not None,
        )
    except RunNotFound as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except RunActiveError as e:
        # Run.log() opens the JSONL with O_CREAT on every event, so
        # unlinking under a live run lets the next event recreate the
        # path with the earlier event stream gone. Cancel first.
        raise HTTPException(status_code=409, detail=str(e)) from e
    return {"ok": True, "run_id": run_id}


# ---- Prompts ----------------------------------------------------------------


@router.get("/api/workspaces/{workspace}/prompts")
def api_list_prompts(workspace: str) -> list[dict[str, Any]]:
    """List prompts with derived `roles` for each row.

    Roles are inferred from references in the workspace, not stored on
    the Prompt. A prompt is `coach` if any kind=orchestrator agent
    links to it via `prompt_id`. A prompt is `target` if any kind=solver
    agent links to it OR if it appears as `target_prompt_id` in any
    loop. Both can be true for one prompt.

    The join is workspace-scoped and small in practice (O(10) agents,
    O(100) loops), so per-request derivation is cheap and stays correct
    as agents/loops change. No caching.
    """
    from observe.agents import AgentStore
    from observe.evolution import EvolutionStore

    _validate_slug(workspace, "workspace id")
    rows = _prompt_service.list(workspace)

    coach_ids: set[str] = set()
    target_ids: set[str] = set()
    try:
        for a in AgentStore().list(workspace=workspace):
            pid = a.prompt_id
            if not pid:
                continue
            if a.kind == "orchestrator":
                coach_ids.add(pid)
            else:
                target_ids.add(pid)
    except Exception:  # noqa: BLE001
        # An agents-dir read failure shouldn't break the prompt list.
        pass
    try:
        for loop in EvolutionStore().list(workspace=workspace):
            target_ids.add(loop.target_prompt_id)
    except Exception:  # noqa: BLE001
        pass

    for row in rows:
        pid = row.get("id")
        roles: list[str] = []
        if pid in coach_ids:
            roles.append("coach")
        if pid in target_ids:
            roles.append("target")
        row["roles"] = roles
    return rows


@router.get("/api/workspaces/{workspace}/prompts/{prompt_id}")
def api_get_prompt(workspace: str, prompt_id: str) -> dict[str, Any]:
    _validate_slug(workspace, "workspace id")
    _validate_slug(prompt_id, "prompt id")
    try:
        prompt = _prompt_service.get(workspace, prompt_id)
    except PromptNotFound as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return PromptService.to_dict(prompt)


@router.delete(
    "/api/workspaces/{workspace}/prompts/{prompt_id}",
    dependencies=[Depends(assert_launch_allowed)],
)
async def api_delete_prompt(workspace: str, prompt_id: str) -> dict[str, Any]:
    _validate_slug(workspace, "workspace id")
    _validate_slug(prompt_id, "prompt id")
    try:
        _prompt_service.delete(workspace, prompt_id)
    except PromptNotFound as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    await _realtime_service.publish_workspace(
        workspace,
        {"type": "prompt_deleted", "workspace": workspace, "prompt_id": prompt_id},
    )
    return {"ok": True, "id": prompt_id}


@router.post(
    "/api/workspaces/{workspace}/prompts",
    dependencies=[Depends(assert_launch_allowed)],
)
async def api_save_prompt(workspace: str, body: PromptSave) -> dict[str, Any]:
    _validate_slug(workspace, "workspace id")
    try:
        prompt = _prompt_service.save(
            workspace,
            prompt_id=body.id,
            name=body.name,
            body=body.body,
            variables=body.variables,
        )
    except PromptValidationError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except PromptNotFound as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    await _realtime_service.publish_workspace(
        workspace,
        {
            "type": "prompt_changed",
            "workspace": workspace,
            "prompt_id": prompt.id,
            "head_version_id": prompt.head_version_id,
        },
    )
    return PromptService.to_dict(prompt)


# ---- Coach prompts (kind-specific view) -------------------------------------
#
# Presentation-layer routes for coach prompts. The list endpoint returns
# only prompts referenced by `kind=orchestrator` agents and attaches a
# `linked_agent_count` per row (the divergent stats column for the coach
# kind). The mint endpoint creates a new prompt seeded with the default
# coach body so "+ new coach prompt" lands the user in an editor with
# a meaningful starting point. CRUD on individual prompts (GET / PUT /
# DELETE on /prompts/{id}) stays shared — same Prompt entity.


@router.get("/api/workspaces/{workspace}/coach-prompts")
def api_list_coach_prompts(workspace: str) -> list[dict[str, Any]]:
    _validate_slug(workspace, "workspace id")
    return _coach_prompt_view.list(workspace)


@router.post(
    "/api/workspaces/{workspace}/coach-prompts",
    dependencies=[Depends(assert_launch_allowed)],
)
async def api_mint_coach_prompt(workspace: str, body: CoachPromptCreate) -> dict[str, Any]:
    _validate_slug(workspace, "workspace id")
    try:
        result = _coach_prompt_view.mint(workspace, name=body.name, body=body.body)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    await _realtime_service.publish_workspace(
        workspace,
        {
            "type": "prompt_changed",
            "workspace": workspace,
            "prompt_id": result["id"],
            "head_version_id": result["head_version_id"],
        },
    )
    return result


# ---- Target prompts (kind-specific view) ------------------------------------
#
# Mirror shape of coach-prompts. The list endpoint returns prompts
# referenced as solver-agent prompts OR as loop targets, attaching
# `n_runs / n_solved / total_cost_usd` per row (the divergent stats
# column for the target kind). Mint endpoint seeds an empty body —
# target prompts are domain-specific.


@router.get("/api/workspaces/{workspace}/target-prompts")
def api_list_target_prompts(workspace: str) -> list[dict[str, Any]]:
    _validate_slug(workspace, "workspace id")
    return _target_prompt_view.list(workspace)


@router.post(
    "/api/workspaces/{workspace}/target-prompts",
    dependencies=[Depends(assert_launch_allowed)],
)
async def api_mint_target_prompt(workspace: str, body: TargetPromptCreate) -> dict[str, Any]:
    _validate_slug(workspace, "workspace id")
    try:
        result = _target_prompt_view.mint(workspace, name=body.name, body=body.body)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    await _realtime_service.publish_workspace(
        workspace,
        {
            "type": "prompt_changed",
            "workspace": workspace,
            "prompt_id": result["id"],
            "head_version_id": result["head_version_id"],
        },
    )
    return result


# ---- Agents -----------------------------------------------------------------


@router.get("/api/workspaces/{workspace}/agents")
def api_list_agents(workspace: str) -> list[dict[str, Any]]:
    _validate_slug(workspace, "workspace id")
    return [AgentService.to_dict(a) for a in _agent_service.list(workspace)]


@router.get("/api/workspaces/{workspace}/agents/{agent_id}")
def api_get_agent(workspace: str, agent_id: str) -> dict[str, Any]:
    _validate_slug(workspace, "workspace id")
    _validate_slug(agent_id, "agent id")
    try:
        return AgentService.to_dict(_agent_service.get(workspace, agent_id))
    except AgentNotFound as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.post(
    "/api/workspaces/{workspace}/agents",
    dependencies=[Depends(assert_launch_allowed)],
)
async def api_save_agent(workspace: str, body: AgentCreate) -> dict[str, Any]:
    _validate_slug(workspace, "workspace id")
    try:
        agent = _agent_service.create(
            workspace,
            name=body.name,
            provider=body.provider,
            model=body.model,
            tool_set=body.tool_set,
            prompt_id=body.prompt_id,
            default_config=dict(body.default_config),
            kind=body.kind,
        )
    except AgentValidationError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    await _realtime_service.publish_workspace(
        workspace,
        {"type": "agent_changed", "workspace": workspace, "agent_id": agent.id},
    )
    return AgentService.to_dict(agent)


@router.patch(
    "/api/workspaces/{workspace}/agents/{agent_id}",
    dependencies=[Depends(assert_launch_allowed)],
)
async def api_update_agent(workspace: str, agent_id: str, body: AgentPatch) -> dict[str, Any]:
    """PATCH semantics: read-merge-write under the workspace lock. Routed
    through `AgentService.patch` (→ `AgentStore.patch`) so the read and
    the write are inside the same critical section — without that, two
    concurrent patches with disjoint fields lose one of them.
    """
    _validate_slug(workspace, "workspace id")
    _validate_slug(agent_id, "agent id")
    # Only fields the client actually sent are forwarded; absent fields
    # keep their stored value. `provider` is excluded by the schema; `id`
    # / `created_ns` / `updated_ns` aren't declared so they can't slip in.
    partial = body.model_dump(exclude_unset=True)
    try:
        agent = _agent_service.patch(workspace, agent_id, partial)
    except AgentNotFound as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except AgentValidationError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    await _realtime_service.publish_workspace(
        workspace,
        {"type": "agent_changed", "workspace": workspace, "agent_id": agent.id},
    )
    return AgentService.to_dict(agent)


@router.delete(
    "/api/workspaces/{workspace}/agents/{agent_id}",
    dependencies=[Depends(assert_launch_allowed)],
)
async def api_delete_agent(workspace: str, agent_id: str) -> dict[str, Any]:
    _validate_slug(workspace, "workspace id")
    _validate_slug(agent_id, "agent id")
    try:
        _agent_service.delete(workspace, agent_id)
    except AgentNotFound as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    await _realtime_service.publish_workspace(
        workspace,
        {"type": "agent_deleted", "workspace": workspace, "agent_id": agent_id},
    )
    return {"ok": True, "id": agent_id}


# ---- Runs control plane -----------------------------------------------------


@router.post(
    "/api/workspaces/{workspace}/runs",
    dependencies=[Depends(assert_launch_allowed)],
)
async def api_launch_runs(workspace: str, body: LaunchRequest) -> list[dict[str, Any]]:
    _validate_slug(workspace, "workspace id")
    # The workspace from the URL always wins over any value the client
    # might have set in the body — preserves today's "URL is authoritative"
    # contract. `exclude_unset=True` so fields the client didn't send are
    # absent from the dict (LaunchSpec.from_dict applies its own defaults
    # — e.g. `fake_seed=42` — which Pydantic's `None` defaults would
    # silently overwrite).
    spec_dict = body.model_dump(exclude_unset=True)
    spec_dict["workspace"] = workspace
    spec = LaunchSpec.from_dict(spec_dict)
    provider_name = (spec.provider or "fake").lower()
    if provider_name == "fake" and spec.fake_scenario is not None:
        if spec.fake_scenario not in FAKE_SCENARIOS:
            raise HTTPException(
                status_code=400,
                detail=f"unknown fake scenario: {spec.fake_scenario}; "
                f"valid: {sorted(FAKE_SCENARIOS)}",
            )

    async def _publish(ws: str, msg: dict[str, Any]) -> None:
        await hub.publish_workspace(ws, msg)

    try:
        return await launch(spec, registry=registry, publish=_publish)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.post(
    "/api/runs/{run_id}/cancel",
    dependencies=[Depends(assert_launch_allowed)],
)
async def api_cancel_run(run_id: str) -> dict[str, Any]:
    handle = registry.get(run_id)
    parent_cancelled = False
    parent_workspace: str | None = None
    parent_session_id: str | None = None
    if handle is not None:
        parent_workspace = handle.workspace
        parent_session_id = handle.session_id
        parent_cancelled = await registry.cancel(run_id)
        if parent_cancelled:
            await hub.publish_workspace(
                parent_workspace,
                {
                    "type": "run_cancelled",
                    "run_id": run_id,
                    "workspace": parent_workspace,
                    "session_id": parent_session_id,
                },
            )
    descendant_handles = [h for h in registry.snapshot() if h.parent_run_id == run_id]
    descendant_meta = [(h.run_id, h.workspace, h.session_id) for h in descendant_handles]
    descendant_ids = await registry.cancel_descendants(run_id)
    for rid, ws, sid in descendant_meta:
        if rid in descendant_ids:
            await hub.publish_workspace(
                ws,
                {"type": "run_cancelled", "run_id": rid, "workspace": ws, "session_id": sid},
            )
    total = (1 if parent_cancelled else 0) + len(descendant_ids)
    if total == 0:
        raise HTTPException(status_code=404, detail=f"run not active: {run_id}")
    return {"cancelled": total, "run_id": run_id}


@router.get("/api/runs/active")
def api_active_runs() -> list[dict[str, Any]]:
    return registry.active()


@router.get("/api/workspaces/{workspace}/runs/recent")
def api_recent_runs(workspace: str, limit: int = 50) -> list[dict[str, Any]]:
    _validate_slug(workspace, "workspace id")
    # Service self-heals from missing/dirty index (Phase 3); the route
    # stays a thin pass-through.
    return _run_service.recent(workspace, limit=limit)


# ---- Run notes (sidecar) ----------------------------------------------------


# Notes payload limits.
_NOTES_MAX_BODY_BYTES = 256 * 1024
_NOTES_MAX_LABEL = 200
_NOTES_MAX_COMMENTS = 1000
_NOTES_MAX_COMMENT_BODY = 8 * 1024


def _scoped_run_jsonl(workspace: str, session_id: str, run_id: str) -> Path:
    p = observe.run_path(workspace, session_id, run_id)
    if not p.exists():
        raise HTTPException(status_code=404, detail=f"run not found: {run_id}")
    return p


def _parse_etag(request: Request) -> int | None:
    """Parse the optional `If-Match` ETag (the notes' `updated_ns`).

    Accepts either a bare int string (`1700...`) or an HTTP-quoted form
    (`"1700..."`); returns None when the header is absent. A malformed
    header is treated as 'no precondition' rather than an error so a
    client without ETag support still gets last-writer-wins behavior.
    """
    raw = request.headers.get("if-match")
    if not raw:
        return None
    raw = raw.strip().strip('"')
    try:
        return int(raw)
    except ValueError:
        return None


async def _read_notes_body(request: Request) -> dict[str, Any]:
    """Enforce the 256 KiB cap before JSON parsing.

    Trusts Content-Length when present; otherwise reads the raw body and
    enforces the cap on the bytes we actually received.
    """
    cl = request.headers.get("content-length")
    if cl is not None:
        try:
            if int(cl) > _NOTES_MAX_BODY_BYTES:
                raise HTTPException(
                    status_code=413,
                    detail=f"request body exceeds {_NOTES_MAX_BODY_BYTES} bytes",
                )
        except ValueError:
            pass
    raw = await request.body()
    if len(raw) > _NOTES_MAX_BODY_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"request body exceeds {_NOTES_MAX_BODY_BYTES} bytes",
        )
    if not raw:
        return {}
    import json as _json

    try:
        doc = _json.loads(raw)
    except _json.JSONDecodeError as e:
        raise HTTPException(status_code=400, detail=f"invalid JSON: {e}") from e
    if not isinstance(doc, dict):
        raise HTTPException(status_code=400, detail="notes body must be a JSON object")
    return doc


@router.get(
    "/api/workspaces/{workspace}/sessions/{session_id}/runs/{run_id}/notes",
)
def api_get_run_notes_scoped(workspace: str, session_id: str, run_id: str) -> dict[str, Any]:
    _validate_slug(workspace, "workspace id")
    _validate_slug(session_id, "session id")
    _validate_slug(run_id, "run id")
    # 404 if the run jsonl doesn't exist; otherwise return the notes
    # (empty notes shape for an absent sidecar). Mirror the /summary
    # warmup grace: a freshly-launched run is in the registry but
    # hasn't flushed its JSONL yet — return the empty-notes shape so
    # the inspector renders cleanly without the browser logging
    # `console.error` on a transient 404.
    p = observe.run_path(workspace, session_id, run_id)
    if not p.exists():
        handle = registry.get(run_id)
        if handle is not None and handle.workspace == workspace and handle.session_id == session_id:
            return {
                "run_id": run_id,
                "label": "",
                "score": None,
                "comments": [],
                "updated_ns": 0,
            }
        raise HTTPException(status_code=404, detail=f"run not found: {run_id}")
    return NotesService.to_dict(_notes_service.get(workspace, session_id, run_id))


@router.put(
    "/api/workspaces/{workspace}/sessions/{session_id}/runs/{run_id}/notes",
    dependencies=[Depends(assert_launch_allowed)],
)
async def api_put_run_notes_scoped(
    workspace: str, session_id: str, run_id: str, request: Request
) -> dict[str, Any]:
    """Scalars-only PUT (label/score). Comments arrive via the
    dedicated /comments endpoints. Optional `If-Match` header carries the
    last-seen `updated_ns`; mismatch returns 412 with the current notes
    body so the client can re-merge.
    """
    _validate_slug(workspace, "workspace id")
    _validate_slug(session_id, "session id")
    _validate_slug(run_id, "run id")
    _scoped_run_jsonl(workspace, session_id, run_id)
    # Body-size cap is enforced before Pydantic parses to keep the 413
    # path correct on huge payloads (Pydantic would happily JSON-decode
    # 256 MiB before flagging anything).
    raw = await _read_notes_body(request)
    try:
        scalars = NotesScalarsUpdate.model_validate(raw)
    except Exception as e:  # pydantic.ValidationError
        raise HTTPException(status_code=400, detail=str(e)) from e
    expected = _parse_etag(request)
    # PATCH semantics: only forward fields the client explicitly sent.
    # `model_dump(exclude_unset=True)` is the contract — Pydantic defaults
    # don't leak through and silently clobber stored values. Pre-fix this
    # endpoint used `update_scalars` (full replace), so a partial PUT of
    # `{label: "foo"}` wiped any score the user had saved earlier.
    sent = scalars.model_dump(exclude_unset=True)
    try:
        written = _notes_service.patch_scalars(
            workspace,
            session_id,
            run_id,
            fields=sent,
            expected_updated_ns=expected,
        )
    except StaleNotes as e:
        # 412 carries the current notes body so the client can re-merge
        # scalar fields without an extra GET round-trip.
        current = _notes_service.get(workspace, session_id, run_id)
        raise HTTPException(
            status_code=412,
            detail={
                "current_updated_ns": e.current_updated_ns,
                "notes": NotesService.to_dict(current),
            },
        ) from e
    return NotesService.to_dict(written)


@router.post(
    "/api/workspaces/{workspace}/sessions/{session_id}/runs/{run_id}/notes/comments",
    dependencies=[Depends(assert_launch_allowed)],
)
async def api_append_run_notes_comment(
    workspace: str, session_id: str, run_id: str, body: NotesCommentAppend
) -> dict[str, Any]:
    """Append a single comment atomically. Concurrent appends from two
    clients both land. No ETag — append is unconditional by design.
    """
    _validate_slug(workspace, "workspace id")
    _validate_slug(session_id, "session id")
    _validate_slug(run_id, "run id")
    _scoped_run_jsonl(workspace, session_id, run_id)
    # Enforce the cap INSIDE the workspace lock by passing it down to
    # `append_comment`. Two near-limit concurrent appends now serialize
    # and the second one 413s without writing — earlier this check ran
    # AFTER the write, so two requests near the limit could both land.
    try:
        written = _notes_service.append_comment(
            workspace,
            session_id,
            run_id,
            ts_ns=body.ts_ns,
            author=body.author,
            body=body.body,
            max_comments=_NOTES_MAX_COMMENTS,
        )
    except CommentLimitExceeded as e:
        raise HTTPException(
            status_code=413,
            detail=f"too many comments (max {_NOTES_MAX_COMMENTS})",
        ) from e
    return NotesService.to_dict(written)


@router.delete(
    "/api/workspaces/{workspace}/sessions/{session_id}/runs/{run_id}/notes/comments/{ts_ns}",
    dependencies=[Depends(assert_launch_allowed)],
)
async def api_delete_run_notes_comment(
    workspace: str, session_id: str, run_id: str, ts_ns: int
) -> dict[str, Any]:
    """Remove a comment by `ts_ns`. No-op if no matching comment exists."""
    _validate_slug(workspace, "workspace id")
    _validate_slug(session_id, "session id")
    _validate_slug(run_id, "run id")
    _scoped_run_jsonl(workspace, session_id, run_id)
    written = _notes_service.delete_comment(workspace, session_id, run_id, ts_ns=ts_ns)
    return NotesService.to_dict(written)


# ---- WebSockets -------------------------------------------------------------


@router.websocket("/ws/workspaces/{workspace}")
async def workspace_ws(
    websocket: WebSocket,
    workspace: str,
    since_epoch: str | None = None,
    since_seq: int | None = None,
) -> None:
    await websocket.accept()
    try:
        await hub.subscribe_workspace(
            workspace,
            websocket,
            since_epoch=since_epoch,
            since_seq=since_seq,
        )
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await hub.unsubscribe_workspace(workspace, websocket)


@router.websocket("/ws/workspaces/{workspace}/sessions/{session_id}")
async def session_ws(websocket: WebSocket, workspace: str, session_id: str) -> None:
    await websocket.accept()
    try:
        await hub.subscribe(workspace, session_id, websocket)
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await hub.unsubscribe(workspace, session_id, websocket)


# ---- Player-piano UI command channel ----------------------------------------
#
# Single un-scoped WS that fans out navigation/view commands to every open
# dashboard tab. The frontend applies them through the existing `ui` setter
# cascade. A "follow LLM" toggle on the client decides whether to act on
# them — the dashboard ignores commands when the user has opted out.


@router.websocket("/ws/ui")
async def ui_ws(websocket: WebSocket) -> None:
    await websocket.accept()
    try:
        await hub.subscribe_ui(websocket)
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await hub.unsubscribe_ui(websocket)


@router.post("/api/ui/command", dependencies=[Depends(assert_launch_allowed)])
async def post_ui_command(cmd: UICommand) -> dict[str, Any]:
    """Publish a player-piano UI command. The discriminated union has
    already been validated by Pydantic — we just forward the wire shape
    over the `/ws/ui` channel for every open dashboard tab to apply.
    Gated behind `RUBIKS_DASHBOARD_ALLOW_LAUNCH=1` because driving the UI
    from outside is the same trust level as launching runs.

    Response carries `delivered_to`: the live subscriber count that
    received this command. The caller (mcp_control / any HTTP driver)
    branches on it — `delivered_to == 0` means no dashboard tab is
    listening, so the LLM can tell the user to refresh instead of
    silently looking like it succeeded.
    """
    msg: dict[str, Any] = {
        "type": cmd.type,
        "payload": cmd.payload.model_dump(),
    }
    delivered = await _realtime_service.publish_ui(msg)
    return {"ok": True, "type": cmd.type, "delivered_to": delivered}


@router.get("/api/ui/state")
async def get_ui_state() -> dict[str, Any]:
    """Closed-loop read-back: the most recent UI command published, plus
    the current `/ws/ui` subscriber count. Lets a driver verify after a
    sequence ('did the dashboard actually land on the run I navigated
    to?') without re-reading every individual UI store field over HTTP.
    """
    return {
        "last_command": _realtime_service.last_published_ui(),
        "subscriber_count": _realtime_service.count_ui_subscribers(),
    }


# ── Evolution loops ─────────────────────────────────────────────────
#
# Loops spend real money on every iteration. The cost-budget invariant
# is enforced inside OrchestratorService (pre-flight check before each
# iteration); these routes are thin adapters. The two `stop_all` routes
# are the user's last-resort kill switch and MUST stay reachable when
# everything else is broken — they take no body, no path validation
# beyond the workspace slug, and never await the workspace WS broker.


def _loop_to_dict(loop: Any) -> dict[str, Any]:
    """Serialize EvolutionLoop (and its nested Iteration list) to JSON."""
    return asdict(loop)


@router.post(
    "/api/workspaces/{workspace}/loops",
    dependencies=[Depends(assert_launch_allowed)],
)
async def api_start_loop(
    workspace: str, request: LoopStartRequest
) -> dict[str, Any]:
    workspace = _validate_slug(workspace, "workspace")
    try:
        loop = await _orchestrator_service.start(
            workspace=workspace,
            target_prompt_id=request.target_prompt_id,
            orchestrator_agent_id=request.orchestrator_agent_id,
            solver_agent_id=request.solver_agent_id,
            iteration_budget=request.iteration_budget,
            cost_budget_usd=request.cost_budget_usd,
            score_target=request.score_target,
        )
    except LoopAlreadyExists as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return _loop_to_dict(loop)


@router.get("/api/workspaces/{workspace}/loops")
def api_list_loops(workspace: str) -> list[dict[str, Any]]:
    workspace = _validate_slug(workspace, "workspace")
    return [_loop_to_dict(lp) for lp in _orchestrator_service.list(workspace=workspace)]


@router.get("/api/workspaces/{workspace}/loops/{loop_id}")
def api_get_loop(workspace: str, loop_id: str) -> dict[str, Any]:
    workspace = _validate_slug(workspace, "workspace")
    try:
        loop = _orchestrator_service.get(workspace=workspace, loop_id=loop_id)
    except LoopNotFound as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return _loop_to_dict(loop)


@router.delete(
    "/api/workspaces/{workspace}/loops/{loop_id}",
    dependencies=[Depends(assert_launch_allowed)],
)
async def api_cancel_loop(workspace: str, loop_id: str) -> dict[str, Any]:
    workspace = _validate_slug(workspace, "workspace")
    try:
        return await _orchestrator_service.cancel(
            workspace=workspace, loop_id=loop_id
        )
    except LoopNotFound as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.post(
    "/api/workspaces/{workspace}/loops/stop_all",
    dependencies=[Depends(assert_launch_allowed)],
)
async def api_stop_all_loops_workspace(workspace: str) -> dict[str, Any]:
    """Workspace-scoped emergency stop. Cancels every running loop in
    the workspace and terminates every loop-attributed sub-run."""
    workspace = _validate_slug(workspace, "workspace")
    return await _orchestrator_service.stop_all(workspace=workspace)


@router.post(
    "/api/loops/stop_all",
    dependencies=[Depends(assert_launch_allowed)],
)
async def api_stop_all_loops_global() -> dict[str, Any]:
    """**Emergency** — stop every running loop in every workspace and
    terminate every loop-attributed sub-run. Returns inside ~6s wall
    clock; whatever isn't terminal at that point is reported in the
    `orphaned` list. Idempotent — safe to call repeatedly."""
    return await _orchestrator_service.stop_all()


@router.get("/api/loops/active")
def api_active_loops() -> list[dict[str, Any]]:
    """Cross-workspace listing of running loops. Used by the TopBar's
    EmergencyStopButton on mount and after a hard refresh — without
    this, the button would only render once a `loop_iteration_started`
    WS event arrived, leaving the kill switch invisible during the
    first iteration of a recovered loop."""
    out: list[dict[str, Any]] = []
    for ws in _workspace_store.list():
        for lp in _orchestrator_service.list(workspace=ws.id):
            if lp.status != "running":
                continue
            last_score: float | None = None
            iter_index = -1
            if lp.iterations:
                last = lp.iterations[-1]
                last_score = last.score
                iter_index = last.index
            out.append(
                {
                    "loop_id": lp.id,
                    "workspace": lp.workspace,
                    "target_prompt_id": lp.target_prompt_id,
                    "iteration": iter_index,
                    "iteration_budget": lp.iteration_budget,
                    "cost_used_usd": lp.cost_used_usd,
                    "cost_budget_usd": lp.cost_budget_usd,
                    "score": last_score,
                }
            )
    return out
