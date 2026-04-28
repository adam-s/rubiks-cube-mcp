"""FastAPI JSON API over the workspace/session/run JSONL files."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

import observe
from cube import SOLVED
from fastapi import APIRouter, Body, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect

from dashboard.control import FAKE_SCENARIOS, LaunchSpec, RunRegistry, assert_launch_allowed, launch
from dashboard.realtime import Hub
from observe.agents import Agent, AgentStore
from observe.notes import RunNotes, Comment, notes_path, read_notes, write_notes
from observe.paths import _safe_slug
from observe.prompts import PromptStore, make_prompt_input
from observe.workspaces import Workspace, WorkspaceStore

router = APIRouter()

hub = Hub()
registry = RunRegistry()
_workspace_store = WorkspaceStore()
_prompt_store = PromptStore()
_agent_store = AgentStore()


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


@router.post("/api/_debug/log")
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
    return [asdict(w) for w in _workspace_store.list()]


@router.post("/api/workspaces", dependencies=[Depends(assert_launch_allowed)])
def create_workspace(body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    wid = body.get("id")
    if not wid:
        raise HTTPException(status_code=400, detail="id required")
    _validate_slug(wid, "workspace id")
    ws = Workspace(
        id=wid,
        name=body.get("name") or wid,
        description=body.get("description", ""),
        default_provider=body.get("default_provider"),
        default_model=body.get("default_model"),
        default_tool_set=body.get("default_tool_set"),
        tags=list(body.get("tags") or []),
    )
    return asdict(_workspace_store.put(ws))


@router.get("/api/workspaces/{workspace}")
def get_workspace(workspace: str) -> dict[str, Any]:
    _validate_slug(workspace, "workspace id")
    try:
        return asdict(_workspace_store.get(workspace))
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.put("/api/workspaces/{workspace}", dependencies=[Depends(assert_launch_allowed)])
def update_workspace(workspace: str, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    _validate_slug(workspace, "workspace id")
    try:
        existing = _workspace_store.get(workspace)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    merged = Workspace(
        id=existing.id,
        name=body.get("name", existing.name),
        description=body.get("description", existing.description),
        default_provider=body.get("default_provider", existing.default_provider),
        default_model=body.get("default_model", existing.default_model),
        default_tool_set=body.get("default_tool_set", existing.default_tool_set),
        tags=list(body.get("tags", existing.tags)),
        created_ns=existing.created_ns,
    )
    return asdict(_workspace_store.put(merged))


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
    if not _workspace_store.exists(workspace):
        raise HTTPException(status_code=404, detail=f"workspace not found: {workspace}")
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
    return observe.list_runs(workspace, session_id)


@router.get("/api/workspaces/{workspace}/sessions/{session_id}/runs/{run_id}")
def get_run(workspace: str, session_id: str, run_id: str) -> dict[str, Any]:
    _validate_slug(workspace, "workspace id")
    _validate_slug(session_id, "session id")
    _validate_slug(run_id, "run id")
    try:
        events = observe.read_events(workspace, session_id, run_id)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return {"events": events}


@router.get("/api/workspaces/{workspace}/sessions/{session_id}/runs/{run_id}/summary")
def get_run_summary(workspace: str, session_id: str, run_id: str) -> dict[str, Any]:
    _validate_slug(workspace, "workspace id")
    _validate_slug(session_id, "session id")
    _validate_slug(run_id, "run id")
    try:
        return observe.summarize_run(workspace, session_id, run_id)
    except FileNotFoundError as e:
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
    p = observe.run_path(workspace, session_id, run_id)
    if not p.exists():
        raise HTTPException(status_code=404, detail=f"run not found: {run_id}")
    # Refuse to delete an active run. Run.log() opens the JSONL with O_CREAT
    # on every event, so unlinking under a live run lets the next event
    # recreate the path with the earlier event stream gone. Cancel first.
    if registry.get(run_id) is not None:
        raise HTTPException(
            status_code=409,
            detail=f"run is active; cancel before deleting: {run_id}",
        )
    p.unlink()
    n = notes_path(p)
    if n.exists():
        n.unlink()
    return {"ok": True, "run_id": run_id}


# ---- Prompts ----------------------------------------------------------------


@router.get("/api/workspaces/{workspace}/prompts")
def api_list_prompts(workspace: str) -> list[dict[str, Any]]:
    _validate_slug(workspace, "workspace id")
    return _prompt_store.list(workspace=workspace)


@router.get("/api/workspaces/{workspace}/prompts/{prompt_id}")
def api_get_prompt(workspace: str, prompt_id: str) -> dict[str, Any]:
    _validate_slug(workspace, "workspace id")
    _validate_slug(prompt_id, "prompt id")
    try:
        prompt = _prompt_store.get(prompt_id, workspace=workspace)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return {
        "id": prompt.id,
        "name": prompt.name,
        "head_version_id": prompt.head_version_id,
        "versions": [asdict(v) for v in prompt.versions],
    }


@router.delete(
    "/api/workspaces/{workspace}/prompts/{prompt_id}",
    dependencies=[Depends(assert_launch_allowed)],
)
async def api_delete_prompt(workspace: str, prompt_id: str) -> dict[str, Any]:
    _validate_slug(workspace, "workspace id")
    _validate_slug(prompt_id, "prompt id")
    if not _prompt_store.exists(prompt_id, workspace=workspace):
        raise HTTPException(status_code=404, detail=f"prompt not found: {prompt_id}")
    _prompt_store.delete(prompt_id, workspace=workspace)
    await hub.publish_workspace(
        workspace,
        {"type": "prompt_deleted", "workspace": workspace, "prompt_id": prompt_id},
    )
    return {"ok": True, "id": prompt_id}


@router.post(
    "/api/workspaces/{workspace}/prompts",
    dependencies=[Depends(assert_launch_allowed)],
)
async def api_save_prompt(workspace: str, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    _validate_slug(workspace, "workspace id")
    # `body` field is always required. `name` is required when minting a new
    # prompt, but for an existing prompt (id provided) we inherit it from
    # the stored doc — that's what the +New version flow on the frontend
    # relies on, since the dialog only knows the id and the new body.
    if not isinstance(body.get("body"), str):
        raise HTTPException(status_code=400, detail="body required")
    name = body.get("name")
    if not name:
        prompt_id = body.get("id")
        if not prompt_id:
            raise HTTPException(status_code=400, detail="name required for new prompts")
        try:
            existing = _prompt_store.get(prompt_id, workspace=workspace)
        except FileNotFoundError as e:
            raise HTTPException(status_code=404, detail=str(e)) from e
        name = existing.name
    prompt = _prompt_store.put(
        make_prompt_input(
            id=body.get("id"),
            name=name,
            body=body["body"],
            variables=body.get("variables"),
            tags=body.get("tags"),
        ),
        workspace=workspace,
    )
    await hub.publish_workspace(
        workspace,
        {
            "type": "prompt_changed",
            "workspace": workspace,
            "prompt_id": prompt.id,
            "head_version_id": prompt.head_version_id,
        },
    )
    return {
        "id": prompt.id,
        "name": prompt.name,
        "head_version_id": prompt.head_version_id,
        "versions": [asdict(v) for v in prompt.versions],
    }


# ---- Agents -----------------------------------------------------------------


def _agent_dict(a) -> dict[str, Any]:
    return asdict(a)


@router.get("/api/workspaces/{workspace}/agents")
def api_list_agents(workspace: str) -> list[dict[str, Any]]:
    _validate_slug(workspace, "workspace id")
    return [_agent_dict(a) for a in _agent_store.list(workspace=workspace)]


@router.get("/api/workspaces/{workspace}/agents/{agent_id}")
def api_get_agent(workspace: str, agent_id: str) -> dict[str, Any]:
    _validate_slug(workspace, "workspace id")
    _validate_slug(agent_id, "agent id")
    try:
        return _agent_dict(_agent_store.get(agent_id, workspace=workspace))
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.post(
    "/api/workspaces/{workspace}/agents",
    dependencies=[Depends(assert_launch_allowed)],
)
async def api_save_agent(workspace: str, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    _validate_slug(workspace, "workspace id")
    if not body.get("name") or not body.get("provider"):
        raise HTTPException(status_code=400, detail="name and provider required")
    try:
        agent = _agent_store.put(
            Agent(
                id="",
                name=body["name"],
                provider=body["provider"],
                model=body.get("model"),
                tool_set=body.get("tool_set"),
                prompt_id=body.get("prompt_id"),
                default_config=dict(body.get("default_config") or {}),
                kind=body.get("kind", "solver"),
            ),
            workspace=workspace,
        )
    except TypeError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    await hub.publish_workspace(
        workspace,
        {"type": "agent_changed", "workspace": workspace, "agent_id": agent.id},
    )
    return _agent_dict(agent)


@router.put(
    "/api/workspaces/{workspace}/agents/{agent_id}",
    dependencies=[Depends(assert_launch_allowed)],
)
async def api_update_agent(
    workspace: str, agent_id: str, body: dict[str, Any] = Body(...)
) -> dict[str, Any]:
    _validate_slug(workspace, "workspace id")
    _validate_slug(agent_id, "agent id")
    try:
        cur = _agent_store.get(agent_id, workspace=workspace)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    merged = Agent(
        id=cur.id,
        name=body.get("name") if body.get("name") is not None else cur.name,
        provider=cur.provider,
        model=body.get("model") if "model" in body else cur.model,
        tool_set=body.get("tool_set") if "tool_set" in body else cur.tool_set,
        prompt_id=body.get("prompt_id") if "prompt_id" in body else cur.prompt_id,
        default_config=dict(body["default_config"]) if body.get("default_config") is not None else dict(cur.default_config),
        kind=body.get("kind") if body.get("kind") is not None else cur.kind,
        created_ns=cur.created_ns,
    )
    try:
        agent = _agent_store.put(merged, workspace=workspace)
    except TypeError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    await hub.publish_workspace(
        workspace,
        {"type": "agent_changed", "workspace": workspace, "agent_id": agent.id},
    )
    return _agent_dict(agent)


@router.delete(
    "/api/workspaces/{workspace}/agents/{agent_id}",
    dependencies=[Depends(assert_launch_allowed)],
)
async def api_delete_agent(workspace: str, agent_id: str) -> dict[str, Any]:
    _validate_slug(workspace, "workspace id")
    _validate_slug(agent_id, "agent id")
    if not _agent_store.exists(agent_id, workspace=workspace):
        raise HTTPException(status_code=404, detail=f"agent not found: {agent_id}")
    _agent_store.delete(agent_id, workspace=workspace)
    await hub.publish_workspace(
        workspace,
        {"type": "agent_deleted", "workspace": workspace, "agent_id": agent_id},
    )
    return {"ok": True, "id": agent_id}


# ---- Runs control plane -----------------------------------------------------


@router.post(
    "/api/workspaces/{workspace}/runs",
    dependencies=[Depends(assert_launch_allowed)],
)
async def api_launch_runs(
    workspace: str, body: dict[str, Any] = Body(...)
) -> list[dict[str, Any]]:
    _validate_slug(workspace, "workspace id")
    body = {**body, "workspace": workspace}
    spec = LaunchSpec.from_dict(body)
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
    descendant_meta = [
        (h.run_id, h.workspace, h.session_id) for h in descendant_handles
    ]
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
    out: list[dict[str, Any]] = []
    for s in observe.list_sessions(workspace):
        sid = s["session_id"]
        for r in observe.list_runs(workspace, sid):
            out.append({**r, "session_id": sid, "workspace": workspace})
    out.sort(key=lambda r: r.get("started_ns") or 0, reverse=True)
    return out[: max(0, int(limit))]


# ---- Run notes (sidecar) ----------------------------------------------------


# Notes payload limits.
_NOTES_MAX_BODY_BYTES = 256 * 1024
_NOTES_MAX_LABEL = 200
_NOTES_MAX_TAG = 64
_NOTES_MAX_TAGS = 64
_NOTES_MAX_COMMENTS = 1000
_NOTES_MAX_COMMENT_BODY = 8 * 1024


def _scoped_run_jsonl(workspace: str, session_id: str, run_id: str) -> Path:
    p = observe.run_path(workspace, session_id, run_id)
    if not p.exists():
        raise HTTPException(status_code=404, detail=f"run not found: {run_id}")
    return p


def _pick(d: dict[str, Any], allowed: tuple[str, ...]) -> dict[str, Any]:
    return {k: d[k] for k in allowed if k in d}


def _coerce_int(v: Any, field: str) -> int:
    try:
        return int(v)
    except (TypeError, ValueError) as e:
        raise HTTPException(status_code=400, detail=f"{field} must be int-coercible") from e


def _coerce_score(v: Any) -> float | None:
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError) as e:
        raise HTTPException(status_code=400, detail="score must be float or null") from e


def _build_run_notes(run_id: str, body: dict[str, Any]) -> RunNotes:
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="notes body must be an object")

    label = body.get("label", "") or ""
    if not isinstance(label, str):
        raise HTTPException(status_code=400, detail="label must be a string")
    if len(label) > _NOTES_MAX_LABEL:
        raise HTTPException(
            status_code=400, detail=f"label exceeds {_NOTES_MAX_LABEL} chars"
        )

    raw_tags = body.get("tags") or []
    if not isinstance(raw_tags, list):
        raise HTTPException(status_code=400, detail="tags must be a list")
    if len(raw_tags) > _NOTES_MAX_TAGS:
        raise HTTPException(status_code=400, detail=f"too many tags (max {_NOTES_MAX_TAGS})")
    tags: list[str] = []
    for t in raw_tags:
        if not isinstance(t, str):
            raise HTTPException(status_code=400, detail="each tag must be a string")
        if len(t) > _NOTES_MAX_TAG:
            raise HTTPException(
                status_code=400, detail=f"tag exceeds {_NOTES_MAX_TAG} chars"
            )
        tags.append(t)

    score = _coerce_score(body.get("score"))

    raw_comments = body.get("comments", []) or []
    if not isinstance(raw_comments, list):
        raise HTTPException(status_code=400, detail="comments must be a list")
    if len(raw_comments) > _NOTES_MAX_COMMENTS:
        raise HTTPException(
            status_code=400, detail=f"too many comments (max {_NOTES_MAX_COMMENTS})"
        )
    comments: list[Comment] = []
    for c in raw_comments:
        if not isinstance(c, dict):
            raise HTTPException(status_code=400, detail="each comment must be an object")
        picked = _pick(c, ("ts_ns", "author", "body"))
        if "ts_ns" not in picked or "author" not in picked or "body" not in picked:
            raise HTTPException(
                status_code=400,
                detail="each comment requires ts_ns, author, body",
            )
        if not isinstance(picked["author"], str) or not isinstance(picked["body"], str):
            raise HTTPException(
                status_code=400, detail="comment author/body must be strings"
            )
        if len(picked["body"]) > _NOTES_MAX_COMMENT_BODY:
            raise HTTPException(
                status_code=400,
                detail=f"comment body exceeds {_NOTES_MAX_COMMENT_BODY} bytes",
            )
        picked["ts_ns"] = _coerce_int(picked["ts_ns"], "ts_ns")
        try:
            comments.append(Comment(**picked))
        except (TypeError, ValueError) as e:
            raise HTTPException(status_code=400, detail=f"invalid comment: {e}") from e

    try:
        return RunNotes(
            run_id=run_id,
            label=label,
            tags=tags,
            score=score,
            comments=comments,
        )
    except (TypeError, ValueError) as e:
        raise HTTPException(status_code=400, detail=f"invalid notes: {e}") from e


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
def api_get_run_notes_scoped(
    workspace: str, session_id: str, run_id: str
) -> dict[str, Any]:
    _validate_slug(workspace, "workspace id")
    _validate_slug(session_id, "session id")
    _validate_slug(run_id, "run id")
    jsonl = _scoped_run_jsonl(workspace, session_id, run_id)
    notes = read_notes(notes_path(jsonl), run_id=run_id)
    return asdict(notes)


@router.put(
    "/api/workspaces/{workspace}/sessions/{session_id}/runs/{run_id}/notes",
    dependencies=[Depends(assert_launch_allowed)],
)
async def api_put_run_notes_scoped(
    workspace: str, session_id: str, run_id: str, request: Request
) -> dict[str, Any]:
    _validate_slug(workspace, "workspace id")
    _validate_slug(session_id, "session id")
    _validate_slug(run_id, "run id")
    body = await _read_notes_body(request)
    jsonl = _scoped_run_jsonl(workspace, session_id, run_id)
    notes = _build_run_notes(run_id, body)
    written = write_notes(notes_path(jsonl), notes)
    return asdict(written)


# ---- WebSockets -------------------------------------------------------------


@router.websocket("/ws/workspaces/{workspace}")
async def workspace_ws(websocket: WebSocket, workspace: str) -> None:
    await websocket.accept()
    try:
        await hub.subscribe_workspace(workspace, websocket)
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
