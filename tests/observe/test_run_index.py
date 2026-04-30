"""Tests for the per-workspace materialized run index (Phase 3)."""

from __future__ import annotations

import json

import pytest
from observe import run_index
from observe.workspaces import Workspace, WorkspaceStore


@pytest.fixture
def ws():
    WorkspaceStore().put(Workspace(id="ws", name="ws"))
    return "ws"


def _entry(run_id: str, started_ns: int = 1_000) -> dict:
    return {
        "run_id": run_id,
        "workspace": "ws",
        "session_id": "sess",
        "status": "completed",
        "started_ns": started_ns,
        "n_events": 1,
        "meta": {},
    }


def test_upsert_then_recent(ws):
    run_index.upsert(ws, _entry("a", started_ns=100))
    run_index.upsert(ws, _entry("b", started_ns=200))
    out = run_index.recent(ws, limit=10)
    ids = [e["run_id"] for e in out]
    assert ids == ["b", "a"]  # newest first


def test_upsert_replaces_existing(ws):
    run_index.upsert(ws, {**_entry("a", started_ns=100), "status": "running"})
    run_index.upsert(ws, _entry("a", started_ns=100))
    cur = run_index.read_index(ws)
    assert cur["a"]["status"] == "completed"


def test_remove_drops_entry(ws):
    run_index.upsert(ws, _entry("a", started_ns=100))
    run_index.upsert(ws, _entry("b", started_ns=200))
    run_index.remove(ws, "a")
    cur = run_index.read_index(ws)
    assert set(cur.keys()) == {"b"}


def test_remove_no_op_when_absent(ws):
    run_index.upsert(ws, _entry("a", started_ns=100))
    run_index.remove(ws, "ghost")  # no error
    assert "a" in run_index.read_index(ws)


def test_dirty_marker_cleared_after_successful_write(ws):
    run_index.upsert(ws, _entry("a", started_ns=100))
    assert not run_index.is_dirty(ws)


def test_rebuild_matches_replay(ws, tmp_path, monkeypatch):
    """`rebuild` must reconstruct every materialized field that
    `/runs/recent` consumes — not just the keyset. The frontend rolls
    these into prompt-row chips and the active-runs strip; if rebuild
    drops `prompt_id` / `agent_id` / `model` / `provider` / `cost_usd` /
    `n_turns`, every UI surface that depends on those fields silently
    rots after a reconcile.
    """
    import observe

    sid = "s"
    rich_meta = {
        "model": "gpt-4o-mini",
        "provider": "openai",
        "agent_id": "agent-x",
        "prompt_id": "prompt-y",
        "prompt_version_id": "v3",
        "sweep_id": "sw1",
        "max_turns": 20,
        "seed": 42,
    }
    p = observe.run_path(ws, sid, "rich")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        json.dumps({"ts_ns": 1, "kind": "run_start", "run_id": "rich", "meta": rich_meta})
        + "\n"
        + json.dumps({
            "ts_ns": 2, "kind": "model_response", "turn": 3,
            "cost_delta_usd": 0.0007, "in_tokens": 400, "out_tokens": 100,
        })
        + "\n"
        + json.dumps({
            "ts_ns": 3, "kind": "model_response", "turn": 5,
            "cost_delta_usd": 0.0013, "in_tokens": 600, "out_tokens": 200,
        })
        + "\n"
        + json.dumps({"ts_ns": 4, "kind": "run_end", "status": "completed"})
        + "\n"
    )

    rebuilt = run_index.rebuild(ws)
    assert "rich" in rebuilt
    entry = rebuilt["rich"]

    # Top-level shape (Phase 3 entry contract).
    assert entry["status"] == "completed"
    assert entry["session_id"] == "s"
    assert entry["workspace"] == "ws"
    assert entry["started_ns"] == 1

    # Materialized meta — these are the fields the UI relies on for the
    # prompt-row chips, the agent grouping, and the sweep aggregations.
    # Dropping any of them in `rebuild` would silently break those views.
    meta = entry["meta"]
    assert meta["model"] == "gpt-4o-mini"
    assert meta["provider"] == "openai"
    assert meta["agent_id"] == "agent-x"
    assert meta["prompt_id"] == "prompt-y"
    assert meta["prompt_version_id"] == "v3"
    assert meta["sweep_id"] == "sw1"
    # Roll-up arithmetic must survive rebuild.
    assert meta["n_turns"] == 5
    assert abs(meta["cost_usd"] - 0.0020) < 1e-9
    # Token totals were added so the sidebar's run-list can show
    # tokens per row alongside cost; pre-fix they were absent from
    # the index and the column read as "—" for every run, even when
    # the JSONL had real in_tokens/out_tokens on every model_response.
    assert meta["tokens_in"] == 1000
    assert meta["tokens_out"] == 300


def test_rebuild_handles_active_runs_without_terminal_event(ws):
    """An active run (no `run_end`) must round-trip through rebuild as
    `status="active"`. Dropping it would break the UI's "live" badge
    after a reconcile."""
    import observe

    p = observe.run_path(ws, "s", "live")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        json.dumps(
            {"ts_ns": 1, "kind": "run_start", "run_id": "live", "meta": {"provider": "fake"}}
        )
        + "\n"
    )
    rebuilt = run_index.rebuild(ws)
    assert "live" in rebuilt
    assert rebuilt["live"]["status"] == "active"


def test_reconcile_on_startup_rebuilds_when_missing(ws, monkeypatch):
    import observe

    p = observe.run_path(ws, "s", "r1")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        json.dumps({"ts_ns": 1, "kind": "run_start", "meta": {}})
        + "\n"
        + json.dumps({"ts_ns": 2, "kind": "run_end", "status": "completed"})
        + "\n"
    )
    # Index doesn't exist yet → rebuild.
    rebuilt = run_index.reconcile_on_startup(ws)
    assert rebuilt is True
    assert "r1" in run_index.read_index(ws)
    # Second call is a no-op.
    rebuilt2 = run_index.reconcile_on_startup(ws)
    assert rebuilt2 is False


def test_reconcile_on_startup_rebuilds_when_dirty(ws):
    import observe

    p = observe.run_path(ws, "s", "r1")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        json.dumps({"ts_ns": 1, "kind": "run_start", "meta": {}})
        + "\n"
        + json.dumps({"ts_ns": 2, "kind": "run_end", "status": "completed"})
        + "\n"
    )
    run_index.upsert(ws, _entry("r1", started_ns=100))
    # Hand-write the dirty marker as if a previous mutation crashed
    # mid-update.
    from observe.workspaces import workspace_dir

    (workspace_dir(ws) / ".runs.index.dirty").touch()
    rebuilt = run_index.reconcile_on_startup(ws)
    assert rebuilt is True
    # After rebuild, marker is gone.
    assert not run_index.is_dirty(ws)


def test_reconcile_detects_drift_from_disk(ws):
    """Regression for the post-finally crash gap: a run's JSONL reaches
    a terminal event but the process dies before `_wrapped`'s finally
    block calls `upsert`. The index file exists and is clean, no dirty
    marker — but a real run on disk is missing from the index. Drift
    detection in `reconcile_on_startup` must catch this and rebuild.
    """
    import observe

    # Simulate: r1 was completed and indexed normally.
    p1 = observe.run_path(ws, "s", "r1")
    p1.parent.mkdir(parents=True, exist_ok=True)
    p1.write_text(
        json.dumps({"ts_ns": 1, "kind": "run_start", "meta": {}})
        + "\n"
        + json.dumps({"ts_ns": 2, "kind": "run_end", "status": "completed"})
        + "\n"
    )
    run_index.upsert(ws, _entry("r1", started_ns=100))

    # Simulate the gap: r2's JSONL hits disk with a terminal event, but
    # the process crashed before the index update, so the index doesn't
    # know about it. No dirty marker — the upsert never started.
    p2 = observe.run_path(ws, "s", "r2")
    p2.write_text(
        json.dumps({"ts_ns": 3, "kind": "run_start", "meta": {}})
        + "\n"
        + json.dumps({"ts_ns": 4, "kind": "run_end", "status": "completed"})
        + "\n"
    )
    assert "r2" not in run_index.read_index(ws)
    assert not run_index.is_dirty(ws)
    assert run_index._index_path(ws).exists()

    # Reconcile must detect the drift and rebuild.
    rebuilt = run_index.reconcile_on_startup(ws)
    assert rebuilt is True
    after = run_index.read_index(ws)
    assert "r1" in after
    assert "r2" in after


def test_reconcile_no_op_when_index_matches_disk(ws):
    """Drift check must NOT rebuild when index already covers every run
    on disk. Otherwise every `/runs/recent` request triggers a needless
    full rebuild.
    """
    import observe

    p = observe.run_path(ws, "s", "r1")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        json.dumps({"ts_ns": 1, "kind": "run_start", "meta": {}})
        + "\n"
        + json.dumps({"ts_ns": 2, "kind": "run_end", "status": "completed"})
        + "\n"
    )
    # Force a full reconcile so the index has r1.
    run_index.reconcile_on_startup(ws)
    assert "r1" in run_index.read_index(ws)
    # Second call: nothing on disk has changed → no rebuild.
    rebuilt2 = run_index.reconcile_on_startup(ws)
    assert rebuilt2 is False
