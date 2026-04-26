"""FastAPI JSON API over the project/session/run JSONL files."""

from __future__ import annotations

from typing import Any

import observe
from cube import SOLVED
from fastapi import APIRouter, Body, Depends, HTTPException, WebSocket, WebSocketDisconnect

from dashboard.control import FAKE_SCENARIOS, LaunchSpec, RunRegistry, assert_launch_allowed, launch
from dashboard.realtime import Hub

router = APIRouter()

# Module-global Hub: one per FastAPI app. Tests that swap data dirs still work
# because subscriptions are keyed on (project, session_id) and the per-test
# isolated data dir means no overlap between tests.
hub = Hub()
registry = RunRegistry()


@router.get("/healthz")
def healthz() -> dict[str, bool]:
    return {"ok": True}


@router.get("/api/models")
def api_list_models() -> list[dict[str, Any]]:
    from dataclasses import asdict

    return [asdict(m) for m in observe.all_models()]


@router.get("/api/projects")
def list_projects() -> list[str]:
    return observe.list_projects()


@router.get("/api/projects/{project}/sessions")
def list_sessions(project: str) -> list[dict[str, Any]]:
    return observe.list_sessions(project)


@router.get("/api/projects/{project}/sessions/{session_id}/runs")
def list_runs(project: str, session_id: str) -> list[dict[str, Any]]:
    return observe.list_runs(project, session_id)


@router.get("/api/projects/{project}/sessions/{session_id}/runs/{run_id}")
def get_run(project: str, session_id: str, run_id: str) -> dict[str, Any]:
    try:
        events = observe.read_events(project, session_id, run_id)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return {"events": events}


@router.get("/api/projects/{project}/sessions/{session_id}/runs/{run_id}/summary")
def get_run_summary(project: str, session_id: str, run_id: str) -> dict[str, Any]:
    try:
        return observe.summarize_run(project, session_id, run_id)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.get("/api/projects/{project}/sessions/{session_id}/runs/{run_id}/state")
def get_run_state(project: str, session_id: str, run_id: str) -> dict[str, str]:
    try:
        events = observe.read_events(project, session_id, run_id)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    facelet = SOLVED.facelet
    for e in events:
        if isinstance(e.get("result_state"), str):
            facelet = e["result_state"]
    return {"facelet": facelet}


# ---- Prompts ----------------------------------------------------------------


@router.get("/api/projects/{project}/prompts")
def api_list_prompts(project: str) -> list[dict[str, Any]]:
    return observe.list_prompts(project)


@router.get("/api/projects/{project}/prompts/{prompt_id}")
def api_get_prompt(project: str, prompt_id: str) -> dict[str, Any]:
    try:
        prompt = observe.get_prompt(project, prompt_id)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    from dataclasses import asdict

    return {
        "id": prompt.id,
        "name": prompt.name,
        "head_version_id": prompt.head_version_id,
        "versions": [asdict(v) for v in prompt.versions],
    }


@router.post(
    "/api/projects/{project}/prompts",
    dependencies=[Depends(assert_launch_allowed)],
)
def api_save_prompt(project: str, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    if not body.get("name") or not isinstance(body.get("body"), str):
        raise HTTPException(status_code=400, detail="name and body required")
    prompt = observe.save_prompt(
        project,
        id=body.get("id"),
        name=body["name"],
        body=body["body"],
        variables=body.get("variables"),
        tags=body.get("tags"),
    )
    from dataclasses import asdict

    return {
        "id": prompt.id,
        "name": prompt.name,
        "head_version_id": prompt.head_version_id,
        "versions": [asdict(v) for v in prompt.versions],
    }


# ---- Agents -----------------------------------------------------------------


def _agent_dict(a) -> dict[str, Any]:
    from dataclasses import asdict

    return asdict(a)


@router.get("/api/projects/{project}/agents")
def api_list_agents(project: str) -> list[dict[str, Any]]:
    return [_agent_dict(a) for a in observe.list_agents(project)]


@router.get("/api/projects/{project}/agents/{agent_id}")
def api_get_agent(project: str, agent_id: str) -> dict[str, Any]:
    try:
        return _agent_dict(observe.get_agent(project, agent_id))
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.post(
    "/api/projects/{project}/agents",
    dependencies=[Depends(assert_launch_allowed)],
)
def api_save_agent(project: str, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    if not body.get("name") or not body.get("provider"):
        raise HTTPException(status_code=400, detail="name and provider required")
    agent = observe.save_agent(
        project,
        name=body["name"],
        provider=body["provider"],
        model=body.get("model"),
        tool_set=body.get("tool_set"),
        prompt_id=body.get("prompt_id"),
        default_config=body.get("default_config"),
        kind=body.get("kind", "solver"),
    )
    return _agent_dict(agent)


@router.put(
    "/api/projects/{project}/agents/{agent_id}",
    dependencies=[Depends(assert_launch_allowed)],
)
def api_update_agent(
    project: str, agent_id: str, body: dict[str, Any] = Body(...)
) -> dict[str, Any]:
    try:
        agent = observe.update_agent(
            project,
            agent_id,
            name=body.get("name"),
            model=body.get("model"),
            tool_set=body.get("tool_set"),
            prompt_id=body.get("prompt_id"),
            default_config=body.get("default_config"),
            kind=body.get("kind"),
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return _agent_dict(agent)


# ---- Runs control plane -----------------------------------------------------


@router.post(
    "/api/projects/{project}/runs",
    dependencies=[Depends(assert_launch_allowed)],
)
async def api_launch_runs(
    project: str, body: dict[str, Any] = Body(...)
) -> list[dict[str, Any]]:
    body = {**body, "project": project}
    spec = LaunchSpec.from_dict(body)
    provider_name = (spec.provider or "fake").lower()
    if provider_name == "fake" and spec.fake_scenario is not None:
        if spec.fake_scenario not in FAKE_SCENARIOS:
            raise HTTPException(
                status_code=400,
                detail=f"unknown fake scenario: {spec.fake_scenario}; "
                f"valid: {sorted(FAKE_SCENARIOS)}",
            )

    async def _publish(proj: str, msg: dict[str, Any]) -> None:
        await hub.publish_project(proj, msg)

    try:
        return await launch(spec, registry=registry, publish=_publish)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.post(
    "/api/runs/{run_id}/cancel",
    dependencies=[Depends(assert_launch_allowed)],
)
async def api_cancel_run(run_id: str) -> dict[str, Any]:
    """Cancel a run plus any active descendants (sweep children).

    Returns 200 with `{cancelled: int}` reflecting how many runs were
    affected (parent + descendants). 404 only when neither the named run
    nor any active descendants exist.
    """
    handle = registry.get(run_id)
    parent_cancelled = False
    parent_project: str | None = None
    parent_session_id: str | None = None
    if handle is not None:
        parent_project = handle.project
        parent_session_id = handle.session_id
        parent_cancelled = await registry.cancel(run_id)
        if parent_cancelled:
            await hub.publish_project(
                parent_project,
                {
                    "type": "run_cancelled",
                    "run_id": run_id,
                    "project": parent_project,
                    "session_id": parent_session_id,
                },
            )
    descendant_handles = [
        registry.get(rid) for rid in list(registry._by_id)
        if (h := registry._by_id.get(rid)) is not None and h.parent_run_id == run_id
    ]
    descendant_meta = [
        (h.run_id, h.project, h.session_id) for h in descendant_handles if h is not None
    ]
    descendant_ids = await registry.cancel_descendants(run_id)
    for rid, proj, sid in descendant_meta:
        if rid in descendant_ids:
            await hub.publish_project(
                proj,
                {"type": "run_cancelled", "run_id": rid, "project": proj, "session_id": sid},
            )
    total = (1 if parent_cancelled else 0) + len(descendant_ids)
    if total == 0:
        raise HTTPException(status_code=404, detail=f"run not active: {run_id}")
    return {"cancelled": total, "run_id": run_id}


@router.get("/api/runs/active")
def api_active_runs() -> list[dict[str, Any]]:
    return registry.active()


@router.get("/api/projects/{project}/runs/recent")
def api_recent_runs(project: str, limit: int = 50) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for s in observe.list_sessions(project):
        sid = s["session_id"]
        for r in observe.list_runs(project, sid):
            out.append({**r, "session_id": sid, "project": project})
    out.sort(key=lambda r: r.get("started_ns") or 0, reverse=True)
    return out[: max(0, int(limit))]


@router.websocket("/ws/projects/{project}")
async def project_ws(websocket: WebSocket, project: str) -> None:
    await websocket.accept()
    try:
        await hub.subscribe_project(project, websocket)
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await hub.unsubscribe_project(project, websocket)


@router.websocket("/ws/projects/{project}/sessions/{session_id}")
async def session_ws(websocket: WebSocket, project: str, session_id: str) -> None:
    await websocket.accept()
    try:
        await hub.subscribe(project, session_id, websocket)
        while True:
            # Client may send pings/keepalives; we ignore the payload.
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await hub.unsubscribe(project, session_id, websocket)
