"""Limits, validation, and run-id ambiguity for the notes endpoints.

Covers HIGH-severity findings:
- 1: PUT scoped notes path is unbounded.
- 2: run-id ambiguity across workspaces (now solved by scoped path).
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
        json.dumps({"ts_ns": 1, "kind": "run_start", "run_id": rid, "meta": {}})
        + "\n"
        + json.dumps({"ts_ns": 2, "kind": "run_end", "status": "abandoned"})
        + "\n"
    )


def _url(workspace: str, sid: str, rid: str) -> str:
    return f"/api/workspaces/{workspace}/sessions/{sid}/runs/{rid}/notes"


# --- Finding 1: body-size and per-field caps ---------------------------------


def test_notes_put_rejects_oversize_body_413(gate_on, isolated_data_dir):
    rid = "1700000000-run001"
    sid = "sess-a"
    _plant_run("default", sid, rid)
    c = TestClient(app)
    # 257 KiB > 256 KiB cap.
    huge = "x" * (256 * 1024 + 1)
    r = c.put(_url("default", sid, rid), content=huge, headers={"content-type": "application/json"})
    assert r.status_code == 413, r.text


def test_notes_put_rejects_long_label_400(gate_on, isolated_data_dir):
    rid = "1700000000-run002"
    sid = "sess-a"
    _plant_run("default", sid, rid)
    c = TestClient(app)
    r = c.put(_url("default", sid, rid), json={"label": "x" * 201})
    assert r.status_code == 400
    assert "label" in r.text.lower()


def test_notes_post_comment_413_when_total_exceeds_cap(gate_on, isolated_data_dir):
    """Phase 1: comments are appended one-at-a-time via POST /comments, so
    'too many comments' is enforced at the cap on each append rather than
    on a full document. Plant 1000 (the cap) directly; the next POST 413s.
    """
    from observe.notes import Comment, append_comment, notes_path

    rid = "1700000000-run005"
    sid = "sess-a"
    _plant_run("default", sid, rid)
    p = notes_path(observe.run_path("default", sid, rid))
    # Bypass the API to seed up to the cap quickly.
    for i in range(1000):
        append_comment(
            p,
            workspace="default",
            run_id=rid,
            comment=Comment(ts_ns=i, author="a", body="b"),
        )
    c = TestClient(app)
    r = c.post(
        _url("default", sid, rid) + "/comments",
        json={"ts_ns": 1_000_001, "author": "a", "body": "b"},
    )
    assert r.status_code == 413, r.text


def test_notes_post_comment_oversize_body_400(gate_on, isolated_data_dir):
    rid = "1700000000-run006"
    sid = "sess-a"
    _plant_run("default", sid, rid)
    c = TestClient(app)
    r = c.post(
        _url("default", sid, rid) + "/comments",
        json={"ts_ns": 1, "author": "a", "body": "x" * (8 * 1024 + 1)},
    )
    assert r.status_code == 400


# --- Finding 3: malformed bodies should 400, never 500 -----------------------


def test_notes_post_comment_missing_field_400(gate_on, isolated_data_dir):
    rid = "1700000000-run007"
    sid = "sess-a"
    _plant_run("default", sid, rid)
    c = TestClient(app)
    r = c.post(_url("default", sid, rid) + "/comments", json={"author": "x"})
    assert r.status_code == 400, r.text


def test_notes_put_silently_drops_comments_in_body(gate_on, isolated_data_dir):
    """Backwards compat: legacy clients that send the full document still
    succeed; the comments field is silently dropped (clients use POST
    /comments now)."""
    rid = "1700000000-run008"
    sid = "sess-a"
    _plant_run("default", sid, rid)
    c = TestClient(app)
    body = {
        "label": "kept",
        "comments": [{"ts_ns": 1, "author": "a", "body": "this gets dropped"}],
    }
    r = c.put(_url("default", sid, rid), json=body)
    assert r.status_code == 200, r.text
    assert r.json()["label"] == "kept"
    # Comments aren't accepted via PUT — must come through POST /comments.
    assert r.json()["comments"] == []


def test_notes_post_comment_non_int_ts_ns_400(gate_on, isolated_data_dir):
    rid = "1700000000-run009"
    sid = "sess-a"
    _plant_run("default", sid, rid)
    c = TestClient(app)
    r = c.post(
        _url("default", sid, rid) + "/comments",
        json={"ts_ns": "foo", "author": "a", "body": "b"},
    )
    assert r.status_code == 400, r.text


def test_notes_put_non_numeric_score_400(gate_on, isolated_data_dir):
    rid = "1700000000-run010"
    sid = "sess-a"
    _plant_run("default", sid, rid)
    c = TestClient(app)
    r = c.put(_url("default", sid, rid), json={"score": "not-a-number"})
    assert r.status_code == 400


def test_notes_put_top_level_not_object_400(gate_on, isolated_data_dir):
    rid = "1700000000-run011"
    sid = "sess-a"
    _plant_run("default", sid, rid)
    c = TestClient(app)
    r = c.put(
        _url("default", sid, rid),
        content=json.dumps([1, 2, 3]),
        headers={"content-type": "application/json"},
    )
    assert r.status_code == 400


# --- Finding 2: run-id collision across workspaces ---------------------------


def test_partial_put_preserves_unset_fields(gate_on, isolated_data_dir):
    """Regression for the PUT-with-Pydantic-defaults silent-clobber smell
    on the notes endpoint (J6 finding).

    Pre-fix: `NotesScalarsUpdate` defaulted `label=""` and `score=None`,
    so a partial PUT of `{"label": "renamed"}` silently nulled out a
    score the user had saved earlier in another tab. PATCH semantics
    via `model_dump(exclude_unset=True)` + `patch_scalars` fixes it —
    fields the client doesn't send keep their stored value.
    """
    workspace, sid, rid = "ws-patch", "s-patch", "r-patch"
    _plant_run(workspace, sid, rid)
    with TestClient(app) as c:
        # Set both label and score.
        r1 = c.put(_url(workspace, sid, rid),
                   json={"label": "first", "score": 0.42})
        assert r1.status_code == 200, r1.text
        body1 = r1.json()
        assert body1["label"] == "first"
        assert body1["score"] == 0.42

        # Partial PUT changing ONLY label — score must survive.
        r2 = c.put(_url(workspace, sid, rid),
                   json={"label": "renamed"})
        assert r2.status_code == 200, r2.text
        body2 = r2.json()
        assert body2["label"] == "renamed"
        assert body2["score"] == 0.42, (
            "score was clobbered — PUT-with-defaults smell still firing"
        )

        # Partial PUT changing ONLY score — label must survive.
        r3 = c.put(_url(workspace, sid, rid),
                   json={"score": 0.99})
        assert r3.status_code == 200, r3.text
        body3 = r3.json()
        assert body3["label"] == "renamed"
        assert body3["score"] == 0.99

        # Empty PUT — both fields keep current values (no-op).
        r4 = c.put(_url(workspace, sid, rid), json={})
        assert r4.status_code == 200, r4.text
        body4 = r4.json()
        assert body4["label"] == "renamed"
        assert body4["score"] == 0.99

        # Explicit null score — caller intent: clear the score.
        r5 = c.put(_url(workspace, sid, rid),
                   json={"score": None})
        assert r5.status_code == 200, r5.text
        body5 = r5.json()
        assert body5["label"] == "renamed"
        assert body5["score"] is None


def test_scoped_notes_route_works_under_collision(gate_on, isolated_data_dir):
    rid = "1700000000-collide2"
    _plant_run("ws-a", "sess-1", rid)
    _plant_run("ws-b", "sess-2", rid)
    c = TestClient(app)
    # Scoped GET unambiguous on either side.
    ga = c.get(_url("ws-a", "sess-1", rid))
    assert ga.status_code == 200, ga.text
    gb = c.get(_url("ws-b", "sess-2", rid))
    assert gb.status_code == 200, gb.text
    # Scoped PUT writes only to the addressed sidecar.
    pa = c.put(_url("ws-a", "sess-1", rid), json={"label": "from-a"})
    assert pa.status_code == 200
    assert pa.json()["label"] == "from-a"
    gb2 = c.get(_url("ws-b", "sess-2", rid)).json()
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


# --- Phase 1: ETag (If-Match) + comment endpoints ---------------------------


def test_notes_put_etag_match_succeeds(gate_on, isolated_data_dir):
    rid = "1700000000-etag1"
    sid = "sess-e"
    _plant_run("default", sid, rid)
    c = TestClient(app)
    first = c.put(_url("default", sid, rid), json={"label": "v1"})
    assert first.status_code == 200
    etag = first.json()["updated_ns"]
    # Send the current ETag → succeeds.
    second = c.put(
        _url("default", sid, rid),
        json={"label": "v2"},
        headers={"If-Match": str(etag)},
    )
    assert second.status_code == 200, second.text
    assert second.json()["label"] == "v2"


def test_notes_put_etag_stale_returns_412_with_current(gate_on, isolated_data_dir):
    rid = "1700000000-etag2"
    sid = "sess-e"
    _plant_run("default", sid, rid)
    c = TestClient(app)
    first = c.put(_url("default", sid, rid), json={"label": "v1"})
    assert first.status_code == 200
    etag = first.json()["updated_ns"]
    # Successful intervening write bumps updated_ns.
    c.put(_url("default", sid, rid), json={"label": "v2"})
    # Now use the *original* ETag → 412 with current body in detail.
    stale = c.put(
        _url("default", sid, rid),
        json={"label": "would-clobber"},
        headers={"If-Match": str(etag)},
    )
    assert stale.status_code == 412, stale.text
    detail = stale.json()["detail"]
    assert detail["current_updated_ns"] > etag
    assert detail["notes"]["label"] == "v2"


def test_notes_post_comment_appends(gate_on, isolated_data_dir):
    rid = "1700000000-cmt1"
    sid = "sess-c"
    _plant_run("default", sid, rid)
    c = TestClient(app)
    r1 = c.post(
        _url("default", sid, rid) + "/comments",
        json={"ts_ns": 1, "author": "u", "body": "first"},
    )
    assert r1.status_code == 200
    assert len(r1.json()["comments"]) == 1
    r2 = c.post(
        _url("default", sid, rid) + "/comments",
        json={"ts_ns": 2, "author": "u", "body": "second"},
    )
    assert r2.status_code == 200
    assert [c["body"] for c in r2.json()["comments"]] == ["first", "second"]


def test_notes_delete_comment_by_ts(gate_on, isolated_data_dir):
    rid = "1700000000-cmt2"
    sid = "sess-c"
    _plant_run("default", sid, rid)
    c = TestClient(app)
    c.post(
        _url("default", sid, rid) + "/comments",
        json={"ts_ns": 11, "author": "u", "body": "a"},
    )
    c.post(
        _url("default", sid, rid) + "/comments",
        json={"ts_ns": 22, "author": "u", "body": "b"},
    )
    r = c.delete(_url("default", sid, rid) + "/comments/11")
    assert r.status_code == 200
    bodies = [x["body"] for x in r.json()["comments"]]
    assert bodies == ["b"]
