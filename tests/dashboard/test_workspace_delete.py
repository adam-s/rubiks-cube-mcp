"""Recursive workspace delete: removes all descendants on disk and cancels
any active runs first.

Pre-fix the endpoint only unlinked workspace.json — sessions/runs/prompts/
agents stayed on disk, hidden by the list endpoint's missing-meta filter.
Disk grew unboundedly and re-creating a workspace under the same id
silently inherited the prior data. Worse, an active run kept writing into
the orphaned dir while the UI showed the workspace as gone, surfacing
stale data on the next create.
"""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path

import observe
import pytest
from dashboard import api as api_mod
from dashboard.app import app
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient


@pytest.fixture(autouse=True)
def fresh_registry():
    api_mod.registry._by_id.clear()
    yield
    api_mod.registry._by_id.clear()


@pytest.fixture
def gate_on(monkeypatch):
    monkeypatch.setenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", "1")
    yield


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def _async_client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def _seed_workspace_with_data(wid: str) -> tuple[Path, str, str]:
    """Create a workspace + a session + a run + a prompt so the recursive
    delete has something non-trivial to remove. Returns the workspace dir
    plus session/run ids for direct disk assertions.
    """
    from observe.workspaces import workspaces_root, WorkspaceStore, Workspace

    WorkspaceStore().put(Workspace(id=wid, name=wid))
    sid = observe.start_session(workspace=wid, meta={"provider": "fake"})
    run = observe.start_run(workspace=wid, session_id=sid, run_id="run-x", meta={})
    run.log("run_end", status="solved")
    return workspaces_root() / wid, sid, run.run_id


def test_delete_workspace_default_rejected(gate_on, isolated_data_dir):
    c = TestClient(app)
    r = c.delete("/api/workspaces/default")
    assert r.status_code == 400
    assert "default" in r.text.lower()


def test_delete_workspace_404_when_missing(gate_on, isolated_data_dir):
    c = TestClient(app)
    r = c.delete("/api/workspaces/no-such-ws")
    assert r.status_code == 404


def test_delete_workspace_removes_all_descendants_on_disk(
    gate_on, isolated_data_dir
):
    wid = "doomed"
    ws_dir, sid, rid = _seed_workspace_with_data(wid)
    # Sanity: data was written.
    assert (ws_dir / "workspace.json").exists()
    assert (ws_dir / "sessions" / sid / "runs" / f"{rid}.jsonl").exists()

    c = TestClient(app)
    r = c.delete(f"/api/workspaces/{wid}")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["id"] == wid
    # Counts are reported so a UI can confirm to the user "we removed N
    # runs across M sessions". A regression that returned counts of zero
    # while the rmtree still happened would be a silent data lie — assert
    # the count matches what we seeded.
    assert body["removed"]["sessions"] == 1
    assert body["removed"]["runs"] == 1

    # On disk: the entire workspace directory must be gone, not just the
    # meta json.
    assert not ws_dir.exists()


@pytest.mark.anyio
async def test_delete_workspace_cancels_active_runs_first(
    gate_on, isolated_data_dir
):
    """If a run is still live, the recursive rmtree would race the run's
    Run.log writer (which opens with O_CREAT on every event) and either
    leave a half-deleted directory or recreate the path with a single
    orphan event. The endpoint must cancel any active handles in the
    workspace before deleting.
    """
    from dashboard.control import RunHandle
    from observe.workspaces import WorkspaceStore, Workspace

    wid = "active-doomed"
    WorkspaceStore().put(Workspace(id=wid, name=wid))

    async def _stalled():
        await asyncio.sleep(60)

    task = asyncio.create_task(_stalled())
    try:
        h = RunHandle(
            run_id="r-live",
            workspace=wid,
            session_id="s-live",
            kind="fake",
            task=task,
            started_ns=time.time_ns(),
        )
        await api_mod.registry.register(h)

        async with _async_client() as c:
            r = await c.delete(f"/api/workspaces/{wid}")
            assert r.status_code == 200, r.text
            body = r.json()
            assert "r-live" in body["cancelled_runs"]

        # The stalled task was cancelled (or already completed), and the
        # registry no longer holds it.
        assert task.cancelled() or task.done()
        assert api_mod.registry.get("r-live") is None
    finally:
        if not task.done():
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass


def test_delete_workspace_then_recreate_starts_clean(gate_on, isolated_data_dir):
    """Re-creating a workspace under the same id after a delete must NOT
    inherit the prior workspace's runs. Pre-fix this regressed because the
    sessions/ subtree wasn't unlinked — the list endpoint filtered by
    missing workspace.json, so creating a new one re-exposed the orphans.
    """
    from observe.workspaces import WorkspaceStore, Workspace

    wid = "phoenix"
    _seed_workspace_with_data(wid)

    c = TestClient(app)
    r = c.delete(f"/api/workspaces/{wid}")
    assert r.status_code == 200, r.text

    # Re-create under the same id and confirm the sessions list is empty.
    WorkspaceStore().put(Workspace(id=wid, name=wid))
    sessions = c.get(f"/api/workspaces/{wid}/sessions").json()
    assert sessions == []
