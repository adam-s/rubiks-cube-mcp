"""Tests for the typed domain event vocabulary.

Pins the wire shape so Phase 5 (resumable WS) and Phase 3 (run index) build
on the same projection.
"""

from __future__ import annotations

from dashboard.domain_events import (
    AgentChanged,
    AgentDeleted,
    PromptChanged,
    PromptDeleted,
    RunCancelled,
    RunEnded,
    RunStarted,
    to_index_entry,
    to_realtime_message,
)


def _envelope() -> dict:
    return {"epoch": "ep-1", "seq": 42, "ts_ns": 1_700_000_000_000_000_000, "workspace": "ws"}


def test_run_started_to_realtime_message():
    ev = RunStarted(
        **_envelope(),
        run_id="r-1",
        session_id="s-1",
        kind="claude_code",
        meta={"provider": "anthropic", "model": "haiku-4-5"},
    )
    msg = to_realtime_message(ev)
    assert msg["type"] == "run_started"
    assert msg["epoch"] == "ep-1"
    assert msg["seq"] == 42
    assert msg["ts_ns"] == 1_700_000_000_000_000_000
    assert msg["workspace"] == "ws"
    assert msg["run_id"] == "r-1"
    assert msg["session_id"] == "s-1"
    assert msg["kind"] == "claude_code"
    assert msg["meta"] == {"provider": "anthropic", "model": "haiku-4-5"}
    assert msg["parent_run_id"] is None
    assert msg["sweep_id"] is None


def test_run_ended_to_realtime_message():
    ev = RunEnded(**_envelope(), run_id="r-1", session_id="s-1", status="completed")
    msg = to_realtime_message(ev)
    assert msg["type"] == "run_ended"
    assert msg["status"] == "completed"


def test_run_cancelled_to_realtime_message():
    ev = RunCancelled(**_envelope(), run_id="r-1", session_id="s-1")
    msg = to_realtime_message(ev)
    assert msg["type"] == "run_cancelled"
    assert msg["run_id"] == "r-1"


def test_prompt_events_to_realtime_message():
    changed = PromptChanged(**_envelope(), prompt_id="p-1", head_version_id="v-3")
    deleted = PromptDeleted(**_envelope(), prompt_id="p-1")
    assert to_realtime_message(changed)["type"] == "prompt_changed"
    assert to_realtime_message(changed)["head_version_id"] == "v-3"
    assert to_realtime_message(deleted)["type"] == "prompt_deleted"


def test_agent_events_to_realtime_message():
    changed = AgentChanged(**_envelope(), agent_id="a-1")
    deleted = AgentDeleted(**_envelope(), agent_id="a-1")
    assert to_realtime_message(changed)["type"] == "agent_changed"
    assert to_realtime_message(deleted)["type"] == "agent_deleted"


def test_run_ended_to_index_entry():
    ev = RunEnded(**_envelope(), run_id="r-1", session_id="s-1", status="completed")
    entry = to_index_entry(ev)
    assert entry == {
        "run_id": "r-1",
        "workspace": "ws",
        "session_id": "s-1",
        "status": "completed",
        "ended_ns": 1_700_000_000_000_000_000,
    }


def test_realtime_message_field_stability():
    """Every event kind round-trips through `to_realtime_message` with the
    common envelope fields preserved. Pins the contract so Phase 5 doesn't
    accidentally drop epoch/seq/ts_ns/workspace.
    """
    events = [
        RunStarted(**_envelope(), run_id="r", session_id="s", kind="k"),
        RunEnded(**_envelope(), run_id="r", session_id="s", status="completed"),
        RunCancelled(**_envelope(), run_id="r", session_id="s"),
        PromptChanged(**_envelope(), prompt_id="p"),
        PromptDeleted(**_envelope(), prompt_id="p"),
        AgentChanged(**_envelope(), agent_id="a"),
        AgentDeleted(**_envelope(), agent_id="a"),
    ]
    for ev in events:
        msg = to_realtime_message(ev)
        assert "type" in msg
        assert msg["epoch"] == "ep-1"
        assert msg["seq"] == 42
        assert msg["ts_ns"] == 1_700_000_000_000_000_000
        assert msg["workspace"] == "ws"
