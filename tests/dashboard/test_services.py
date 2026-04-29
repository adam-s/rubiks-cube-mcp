"""Phase 4 service-layer unit tests.

These exercise the services directly (no FastAPI / TestClient). The point
is that business logic is now reachable without HTTP — extract a service,
call its method, assert. The route-level integration tests still cover
the wire shape.
"""

from __future__ import annotations

import pytest
from dashboard.services.agents import (
    AgentNotFound,
    AgentService,
    AgentValidationError,
)
from dashboard.services.notes import NotesService, StaleNotes
from dashboard.services.prompts import PromptService, PromptValidationError
from dashboard.services.workspaces import (
    WorkspaceAlreadyExists,
    WorkspaceNotFound,
    WorkspaceService,
)


def test_workspace_service_create_get_round_trip(isolated_data_dir):
    s = WorkspaceService()
    s.create(id="w1", name="W1", description="hello")
    got = s.get("w1")
    assert got.id == "w1"
    assert got.name == "W1"


def test_workspace_service_get_missing_raises(isolated_data_dir):
    with pytest.raises(WorkspaceNotFound):
        WorkspaceService().get("ghost")


def test_workspace_service_create_duplicate_raises(isolated_data_dir):
    s = WorkspaceService()
    s.create(id="dupe", name="Dupe")
    # Pre-fix, the second create silently merged via store.put() and the
    # New-workspace dialog closed "successfully" — the user thought they
    # had a fresh workspace when they actually had the existing one
    # re-selected. Use update() to mutate fields on an existing id.
    with pytest.raises(WorkspaceAlreadyExists):
        s.create(id="dupe", name="Different name")
    # And the original record's fields stayed intact.
    assert s.get("dupe").name == "Dupe"


def test_workspace_service_update_merges_partial(isolated_data_dir):
    s = WorkspaceService()
    s.create(id="w1", name="W1", description="orig")
    out = s.update("w1", fields={"description": "new"})
    assert out.description == "new"
    assert out.name == "W1"  # untouched


def test_prompt_service_save_then_get(isolated_data_dir):
    WorkspaceService().create(id="ws", name="ws")
    p = PromptService()
    saved = p.save("ws", prompt_id=None, name="x", body="hello")
    fetched = p.get("ws", saved.id)
    assert fetched.head.body == "hello"


def test_prompt_service_save_existing_inherits_name(isolated_data_dir):
    WorkspaceService().create(id="ws", name="ws")
    p = PromptService()
    first = p.save("ws", prompt_id=None, name="a", body="v1")
    second = p.save("ws", prompt_id=first.id, name=None, body="v2")
    assert second.name == "a"
    assert second.head.body == "v2"


def test_prompt_service_save_new_without_name_raises(isolated_data_dir):
    WorkspaceService().create(id="ws", name="ws")
    with pytest.raises(PromptValidationError):
        PromptService().save("ws", prompt_id=None, name=None, body="x")


def test_agent_service_patch_disjoint_fields(isolated_data_dir):
    WorkspaceService().create(id="ws", name="ws")
    a = AgentService()
    created = a.create("ws", name="agent", provider="openai", model="m1", tool_set="cube")
    a.patch("ws", created.id, {"model": "m2"})
    a.patch("ws", created.id, {"tool_set": "cube_extended"})
    final = a.get("ws", created.id)
    assert final.model == "m2"
    assert final.tool_set == "cube_extended"


def test_agent_service_get_missing_raises(isolated_data_dir):
    WorkspaceService().create(id="ws", name="ws")
    with pytest.raises(AgentNotFound):
        AgentService().get("ws", "ghost")


def test_agent_service_patch_provider_rejected(isolated_data_dir):
    WorkspaceService().create(id="ws", name="ws")
    a = AgentService()
    created = a.create("ws", name="agent", provider="openai")
    with pytest.raises(AgentValidationError):
        a.patch("ws", created.id, {"provider": "anthropic"})


def _seed_run_for_notes(workspace: str, sid: str, rid: str) -> None:
    """Plant an empty run JSONL so notes operations have somewhere to live."""
    import observe

    p = observe.run_path(workspace, sid, rid)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.touch()


def test_notes_service_scalars_etag_round_trip(isolated_data_dir):
    WorkspaceService().create(id="ws", name="ws")
    _seed_run_for_notes("ws", "s", "r1")
    n = NotesService()
    first = n.update_scalars("ws", "s", "r1", label="v1", tags=[], score=None)
    # Stale ETag → StaleNotes.
    with pytest.raises(StaleNotes):
        n.update_scalars(
            "ws",
            "s",
            "r1",
            label="v2",
            tags=[],
            score=None,
            expected_updated_ns=first.updated_ns - 1,
        )
    # Current ETag → succeeds.
    second = n.update_scalars(
        "ws",
        "s",
        "r1",
        label="v2",
        tags=[],
        score=None,
        expected_updated_ns=first.updated_ns,
    )
    assert second.label == "v2"


def test_notes_service_comment_append_then_delete(isolated_data_dir):
    WorkspaceService().create(id="ws", name="ws")
    _seed_run_for_notes("ws", "s", "r1")
    n = NotesService()
    n.append_comment("ws", "s", "r1", ts_ns=10, author="u", body="hello")
    n.append_comment("ws", "s", "r1", ts_ns=20, author="u", body="world")
    cur = n.get("ws", "s", "r1")
    assert [c.body for c in cur.comments] == ["hello", "world"]
    after_delete = n.delete_comment("ws", "s", "r1", ts_ns=10)
    assert [c.body for c in after_delete.comments] == ["world"]


# ---- Side-effect coverage --------------------------------------------------
#
# The smoke tests above only check return shapes. A service that silently
# stops publishing realtime events, stops upserting the run index, or
# stops writing summary sidecars would still pass them. These tests pin
# the side-effect contract that connects services to observers.


def test_prompt_save_publishes_prompt_changed(isolated_data_dir, monkeypatch):
    """Phase 4 routes call `_realtime_service.publish_workspace`
    after every mutation. The service interface itself doesn't publish —
    that's the route's job — but a mutation that returns a `Prompt`
    successfully and yet generates no broadcast (because the route was
    silently disconnected) would be invisible to other tabs.

    Tested at the route level via TestClient because that's where the
    publish wiring lives.
    """
    monkeypatch.setenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", "1")

    from dashboard import api as api_mod
    from dashboard.app import app
    from fastapi.testclient import TestClient

    # Replace publish_workspace with a recorder for the duration of the
    # test so we observe the side effect without spinning up a WS.
    captured: list[tuple[str, dict]] = []

    async def _capture(ws_id: str, msg: dict) -> None:
        captured.append((ws_id, msg))

    original = api_mod._realtime_service.publish_workspace
    api_mod._realtime_service.publish_workspace = _capture  # type: ignore[assignment]
    try:
        WorkspaceService().create(id="ws", name="ws")
        c = TestClient(app)
        r = c.post(
            "/api/workspaces/ws/prompts",
            json={"name": "p1", "body": "hello"},
        )
        assert r.status_code == 200, r.text
    finally:
        api_mod._realtime_service.publish_workspace = original  # type: ignore[assignment]

    types = [m["type"] for _, m in captured]
    assert "prompt_changed" in types
    # Workspace id is preserved on the message payload.
    msg = next(m for _, m in captured if m["type"] == "prompt_changed")
    assert msg["workspace"] == "ws"


def test_agent_patch_publishes_agent_changed(isolated_data_dir):
    from dashboard import api as api_mod
    from dashboard.app import app
    from fastapi.testclient import TestClient

    captured: list[tuple[str, dict]] = []

    async def _capture(ws_id: str, msg: dict) -> None:
        captured.append((ws_id, msg))

    original = api_mod._realtime_service.publish_workspace
    api_mod._realtime_service.publish_workspace = _capture  # type: ignore[assignment]
    try:
        WorkspaceService().create(id="ws", name="ws")
        a = AgentService().create("ws", name="agent", provider="openai", model="m1")
        # The route does the publish, the service does the merge.
        import os

        os.environ["RUBIKS_DASHBOARD_ALLOW_LAUNCH"] = "1"
        c = TestClient(app)
        r = c.patch(f"/api/workspaces/ws/agents/{a.id}", json={"model": "m2"})
        assert r.status_code == 200, r.text
    finally:
        api_mod._realtime_service.publish_workspace = original  # type: ignore[assignment]
        os.environ.pop("RUBIKS_DASHBOARD_ALLOW_LAUNCH", None)

    types = [m["type"] for _, m in captured]
    assert "agent_changed" in types


def test_run_service_summary_writes_sidecar_on_terminal_durable_run(isolated_data_dir):
    """RunService.summary delegates to `observe.summarize_run` with
    `prefer_sidecar=True`. A durable, terminal run must materialize the
    sidecar file — that's what makes Phase 3's O(1) read path actually
    O(1) on the second call.
    """
    import os
    import time as _t

    import observe
    from dashboard.services.runs import RunService

    WorkspaceService().create(id="ws", name="ws")
    sid = observe.start_session(workspace="ws")
    run = observe.start_run(session_id=sid, workspace="ws")
    run.end(status="completed")
    p = observe.run_path("ws", sid, run.run_id)
    sidecar = observe.summary_sidecar_path(p)

    # Backdate mtime past the durability window so the sidecar gets written.
    past = _t.time() - 2.0
    os.utime(p, (past, past))

    RunService().summary("ws", sid, run.run_id)
    assert sidecar.exists(), "summary sidecar should have been materialized"


def test_run_service_recent_self_heals_drift(isolated_data_dir):
    """RunService.recent calls reconcile_on_startup — a run that exists
    on disk but isn't in the index must be picked up. Pins the wiring
    between the service and the drift-detection path added in the Phase 3
    follow-up.
    """
    import json

    import observe
    from dashboard.services.runs import RunService
    from observe import run_index

    WorkspaceService().create(id="ws", name="ws")
    sid = "s"
    p = observe.run_path("ws", sid, "orphan")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        json.dumps({"ts_ns": 1, "kind": "run_start", "run_id": "orphan", "meta": {}})
        + "\n"
        + json.dumps({"ts_ns": 2, "kind": "run_end", "status": "completed"})
        + "\n"
    )
    # Index does not know about `orphan` yet.
    assert "orphan" not in run_index.read_index("ws")

    rows = RunService().recent("ws", limit=10)
    assert any(r["run_id"] == "orphan" for r in rows)


def test_workspace_delete_cancels_active_runs_then_removes_files(isolated_data_dir):
    """The workspace delete flow has two side effects: cancellation of
    active runs and removal of every file under the workspace dir.
    Either silently dropped breaks the user-visible 'delete workspace'
    button.
    """
    import os

    from dashboard import api as api_mod
    from dashboard.app import app
    from fastapi.testclient import TestClient
    from observe.workspaces import workspace_dir

    os.environ["RUBIKS_DASHBOARD_ALLOW_LAUNCH"] = "1"
    try:
        WorkspaceService().create(id="dropme", name="dropme")
        # Plant a prompt + a run JSONL so the rmtree has something to do.
        from observe.prompts import PromptStore, make_prompt_input

        PromptStore().put(make_prompt_input(name="p", body="x"), workspace="dropme")
        import observe

        sid = observe.start_session(workspace="dropme")
        run = observe.start_run(session_id=sid, workspace="dropme")
        run.end(status="completed")

        wsdir = workspace_dir("dropme")
        assert wsdir.exists()

        c = TestClient(app)
        r = c.delete("/api/workspaces/dropme")
        assert r.status_code == 200, r.text
        body = r.json()
        # Counts surfaced to the client must be non-zero where relevant.
        assert body["removed"]["prompts"] == 1
        assert body["removed"]["sessions"] == 1
        assert body["removed"]["runs"] == 1
        # Filesystem followed through.
        assert not wsdir.exists()
        # Cancellation list is empty for a workspace with no active runs,
        # but the field must be present and have list shape (Phase 4c
        # contract — the dashboard surfaces these ids on the post-delete
        # toast).
        assert body["cancelled_runs"] == []
        # Make sure the registry attribute exists (the call would 500 if
        # `cancel_workspace` had been disconnected from the route).
        assert hasattr(api_mod.registry, "cancel_workspace")
    finally:
        os.environ.pop("RUBIKS_DASHBOARD_ALLOW_LAUNCH", None)
