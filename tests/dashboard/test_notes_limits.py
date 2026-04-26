"""Limits, validation, and run-id ambiguity for the notes endpoints.

Covers HIGH-severity findings:
- 1: PUT /api/runs/{run_id}/notes is unbounded.
- 2: run-id ambiguity across workspaces.
- 3: malformed PUT body crashes (TypeError -> 500).
"""

from __future__ import annotations

import json

import observe
import pytest
from dashboard.app import app
from fastapi.testclient import TestClient


@pytest.fixture
def gate_on(monkeypatch):
    monkeypatch.setenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", "1")
    yield


def _plant_run(workspace: str, sid: str, rid: str) -> None:
    p = observe.run_path(workspace, sid, rid)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        json.dumps({"ts_ns": 1, "kind": "run_start", "run_id": rid, "meta": {}}) + "\n"
        + json.dumps({"ts_ns": 2, "kind": "run_end", "status": "abandoned"}) + "\n"
    )


# --- Finding 1: body-size and per-field caps ---------------------------------


def test_notes_put_rejects_oversize_body_413(gate_on, isolated_data_dir):
    rid = "1700000000-run001"
    _plant_run("default", "sess-a", rid)
    c = TestClient(app)
    # 257 KiB > 256 KiB cap.
    huge = "x" * (256 * 1024 + 1)
    r = c.put(f"/api/runs/{rid}/notes", content=huge,
              headers={"content-type": "application/json"})
    assert r.status_code == 413, r.text


def test_notes_put_rejects_long_label_400(gate_on, isolated_data_dir):
    rid = "1700000000-run002"
    _plant_run("default", "sess-a", rid)
    c = TestClient(app)
    r = c.put(f"/api/runs/{rid}/notes", json={"label": "x" * 201})
    assert r.status_code == 400
    assert "label" in r.text.lower()


def test_notes_put_rejects_too_many_tags_400(gate_on, isolated_data_dir):
    rid = "1700000000-run003"
    _plant_run("default", "sess-a", rid)
    c = TestClient(app)
    r = c.put(f"/api/runs/{rid}/notes", json={"tags": [f"t{i}" for i in range(65)]})
    assert r.status_code == 400


def test_notes_put_rejects_long_tag_400(gate_on, isolated_data_dir):
    rid = "1700000000-run004"
    _plant_run("default", "sess-a", rid)
    c = TestClient(app)
    r = c.put(f"/api/runs/{rid}/notes", json={"tags": ["x" * 65]})
    assert r.status_code == 400


def test_notes_put_rejects_too_many_comments_400(gate_on, isolated_data_dir):
    rid = "1700000000-run005"
    _plant_run("default", "sess-a", rid)
    c = TestClient(app)
    body = {
        "comments": [
            {"ts_ns": i, "author": "a", "body": "b"} for i in range(1001)
        ]
    }
    r = c.put(f"/api/runs/{rid}/notes", json=body)
    assert r.status_code == 400


def test_notes_put_rejects_oversize_comment_body_400(gate_on, isolated_data_dir):
    rid = "1700000000-run006"
    _plant_run("default", "sess-a", rid)
    c = TestClient(app)
    body = {"comments": [{"ts_ns": 1, "author": "a", "body": "x" * (8 * 1024 + 1)}]}
    r = c.put(f"/api/runs/{rid}/notes", json=body)
    assert r.status_code == 400


# --- Finding 3: malformed bodies should 400, never 500 -----------------------


def test_notes_put_missing_comment_field_400(gate_on, isolated_data_dir):
    rid = "1700000000-run007"
    _plant_run("default", "sess-a", rid)
    c = TestClient(app)
    r = c.put(f"/api/runs/{rid}/notes", json={"comments": [{"author": "x"}]})
    assert r.status_code == 400, r.text


def test_notes_put_unknown_keys_stripped_then_ok(gate_on, isolated_data_dir):
    rid = "1700000000-run008"
    _plant_run("default", "sess-a", rid)
    c = TestClient(app)
    body = {
        "comments": [
            {"ts_ns": 1, "author": "a", "body": "b", "extra_unknown": "ignored"}
        ],
    }
    r = c.put(f"/api/runs/{rid}/notes", json=body)
    assert r.status_code == 200, r.text


def test_notes_put_non_int_ts_ns_400(gate_on, isolated_data_dir):
    rid = "1700000000-run009"
    _plant_run("default", "sess-a", rid)
    c = TestClient(app)
    r = c.put(
        f"/api/runs/{rid}/notes",
        json={"comments": [{"ts_ns": "foo", "author": "a", "body": "b"}]},
    )
    assert r.status_code == 400, r.text


def test_notes_put_non_numeric_score_400(gate_on, isolated_data_dir):
    rid = "1700000000-run010"
    _plant_run("default", "sess-a", rid)
    c = TestClient(app)
    r = c.put(f"/api/runs/{rid}/notes", json={"score": "not-a-number"})
    assert r.status_code == 400


def test_notes_put_top_level_not_object_400(gate_on, isolated_data_dir):
    rid = "1700000000-run011"
    _plant_run("default", "sess-a", rid)
    c = TestClient(app)
    r = c.put(
        f"/api/runs/{rid}/notes",
        content=json.dumps([1, 2, 3]),
        headers={"content-type": "application/json"},
    )
    assert r.status_code == 400


# --- Finding 2: run-id collision across workspaces ---------------------------


def test_bare_notes_route_409_on_collision(gate_on, isolated_data_dir):
    rid = "1700000000-collide"
    _plant_run("ws-a", "sess-1", rid)
    _plant_run("ws-b", "sess-2", rid)
    c = TestClient(app)
    g = c.get(f"/api/runs/{rid}/notes")
    assert g.status_code == 409, g.text
    p = c.put(f"/api/runs/{rid}/notes", json={"label": "x"})
    assert p.status_code == 409, p.text


def test_scoped_notes_route_works_under_collision(gate_on, isolated_data_dir):
    rid = "1700000000-collide2"
    _plant_run("ws-a", "sess-1", rid)
    _plant_run("ws-b", "sess-2", rid)
    c = TestClient(app)
    # Scoped GET unambiguous on either side.
    ga = c.get(f"/api/workspaces/ws-a/sessions/sess-1/runs/{rid}/notes")
    assert ga.status_code == 200, ga.text
    gb = c.get(f"/api/workspaces/ws-b/sessions/sess-2/runs/{rid}/notes")
    assert gb.status_code == 200, gb.text
    # Scoped PUT writes only to the addressed sidecar.
    pa = c.put(
        f"/api/workspaces/ws-a/sessions/sess-1/runs/{rid}/notes",
        json={"label": "from-a"},
    )
    assert pa.status_code == 200
    assert pa.json()["label"] == "from-a"
    gb2 = c.get(f"/api/workspaces/ws-b/sessions/sess-2/runs/{rid}/notes").json()
    assert gb2["label"] == ""


def test_scoped_notes_404_for_missing(gate_on, isolated_data_dir):
    c = TestClient(app)
    r = c.get("/api/workspaces/ws-a/sessions/sess-1/runs/nope/notes")
    assert r.status_code == 404
    r2 = c.put(
        "/api/workspaces/ws-a/sessions/sess-1/runs/nope/notes",
        json={"label": "x"},
    )
    assert r2.status_code == 404


def test_scoped_notes_400_on_bad_slugs(gate_on, isolated_data_dir):
    c = TestClient(app)
    r = c.get("/api/workspaces/..bad/sessions/s/runs/r/notes")
    assert r.status_code == 400
