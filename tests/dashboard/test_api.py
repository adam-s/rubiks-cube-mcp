import json

import observe
from dashboard.app import app
from fastapi.testclient import TestClient


def test_healthz():
    with TestClient(app) as c:
        r = c.get("/healthz")
        assert r.status_code == 200
        assert r.json() == {"ok": True}


def test_workspaces_default_auto_created(isolated_data_dir):
    # Lifespan startup seeds the `default` workspace.
    with TestClient(app) as c:
        r = c.get("/api/workspaces")
        assert r.status_code == 200
        ids = [w["id"] for w in r.json()]
        assert "default" in ids


def test_create_workspace_duplicate_returns_409(isolated_data_dir, monkeypatch):
    """POST /api/workspaces with an already-existing id must 409, not
    silently merge via the store's idempotent put. Pre-fix the dialog
    closed "successfully" on duplicate, leaving the user thinking they
    created a fresh workspace when they actually got the existing one
    re-selected."""
    monkeypatch.setenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", "1")
    with TestClient(app) as c:
        r1 = c.post("/api/workspaces", json={"id": "ws-dup", "name": "first"})
        assert r1.status_code == 200, r1.text
        r2 = c.post("/api/workspaces", json={"id": "ws-dup", "name": "second"})
        assert r2.status_code == 409, r2.text
        # Original record stays intact (no silent overwrite on the
        # rejected create).
        got = c.get("/api/workspaces/ws-dup").json()
        assert got["name"] == "first"


def test_default_workspace_seeded_before_first_post(isolated_data_dir):
    """First hit is a POST to a new workspace; `default` must still exist
    afterward (regression for finding 6: lifespan seeds, not request handler)."""
    with TestClient(app) as c:
        r = c.post(
            "/api/workspaces",
            json={"id": "foo", "name": "Foo"},
            headers={},
        )
        # assert_launch_allowed gates POST behind RUBIKS_DASHBOARD_ALLOW_LAUNCH;
        # whether it returns 200 or 403, default must already be seeded.
        r2 = c.get("/api/workspaces/default")
        assert r2.status_code == 200, (r.status_code, r2.text)


def test_run_detail(isolated_data_dir):
    workspace = "default"
    sid = "1700000000-sess01"
    rid = "1700000000-abc123"
    p = observe.run_path(workspace, sid, rid)
    p.parent.mkdir(parents=True, exist_ok=True)
    # Also write a session.meta.json so list_sessions returns something sensible.
    (p.parent.parent / "session.meta.json").write_text(
        json.dumps({"started_ns": 1, "meta": {}}), encoding="utf-8"
    )
    events = [
        {"ts_ns": 1, "kind": "run_start", "run_id": rid, "scramble": None, "meta": {}},
        {
            "ts_ns": 2,
            "kind": "tool_call",
            "tool": "apply_moves",
            "args": {"moves": "R"},
            "result_state": "U" * 9 + "R" * 9 + "F" * 9 + "D" * 9 + "L" * 9 + "B" * 9,
            "result": {},
        },
        {"ts_ns": 3, "kind": "run_end", "status": "abandoned"},
    ]
    p.write_text("\n".join(json.dumps(e) for e in events) + "\n")

    with TestClient(app) as c:
        r = c.get("/api/workspaces")
        assert r.status_code == 200
        ids = [w["id"] for w in r.json()]
        assert workspace in ids

        r = c.get(f"/api/workspaces/{workspace}/sessions")
        assert r.status_code == 200
        assert any(s["session_id"] == sid for s in r.json())

        r = c.get(f"/api/workspaces/{workspace}/sessions/{sid}/runs")
        assert r.status_code == 200
        body = r.json()
        assert len(body) == 1 and body[0]["run_id"] == rid

        r = c.get(f"/api/workspaces/{workspace}/sessions/{sid}/runs/{rid}")
        assert r.status_code == 200
        assert len(r.json()["events"]) == 3

        r = c.get(f"/api/workspaces/{workspace}/sessions/{sid}/runs/{rid}/state")
        assert r.status_code == 200
        assert len(r.json()["facelet"]) == 54
