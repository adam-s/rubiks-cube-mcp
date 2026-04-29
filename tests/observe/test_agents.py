"""Round-trip tests for observe.agents (AgentStore shape)."""

from __future__ import annotations

import observe
from observe.agents import Agent, AgentStore


def _new(**kwargs) -> Agent:
    kwargs.setdefault("provider", "openai")
    kwargs.setdefault("name", "x")
    kwargs.setdefault("default_config", {})
    return Agent(id="", **kwargs)


def test_save_and_get():
    s = AgentStore()
    a = s.put(
        _new(
            name="solver",
            provider="openai",
            model="gpt-4o-mini",
            tool_set="cube",
            default_config={"max_turns": 20},
            kind="solver",
        ),
        workspace="default",
    )
    assert a.id
    fetched = s.get(a.id, workspace="default")
    assert fetched.name == "solver"
    assert fetched.provider == "openai"
    assert fetched.tool_set == "cube"
    assert fetched.default_config == {"max_turns": 20}
    assert fetched.kind == "solver"


def test_update_agent_changes_only_provided_fields():
    s = AgentStore()
    a = s.put(_new(name="x", provider="openai", model="m1"), workspace="default")
    cur = s.get(a.id, workspace="default")
    # Caller-side merge mirrors what the api PUT route does.
    merged = Agent(
        id=cur.id,
        name=cur.name,
        provider=cur.provider,
        model="m2",
        tool_set=cur.tool_set,
        prompt_id=cur.prompt_id,
        default_config=dict(cur.default_config),
        kind=cur.kind,
        created_ns=cur.created_ns,
    )
    updated = s.put(merged, workspace="default")
    assert updated.model == "m2"
    assert updated.name == "x"
    assert updated.updated_ns >= a.updated_ns


def test_list_agents_sorted_by_updated():
    s = AgentStore()
    s.put(_new(name="a", provider="openai"), workspace="default")
    b = s.put(_new(name="b", provider="openai"), workspace="default")
    rows = s.list(workspace="default")
    assert rows[0].id == b.id


def test_delete_and_exists():
    s = AgentStore()
    a = s.put(_new(name="trash", provider="openai"), workspace="default")
    assert s.exists(a.id, workspace="default") is True
    s.delete(a.id, workspace="default")
    assert s.exists(a.id, workspace="default") is False


def test_observe_namespace_exports():
    assert hasattr(observe, "AgentStore")
    assert hasattr(observe, "Agent")
    assert hasattr(observe, "agent_store")


def test_tool_set_string_not_iterated_into_chars():
    """Regression: tool_set was typed as list and `list("cube")` produced
    ['c','u','b','e']. tool_set is now a single registry name string."""
    s = AgentStore()
    a = s.put(_new(name="x", provider="fake", tool_set="cube"), workspace="default")
    fetched = s.get(a.id, workspace="default")
    assert fetched.tool_set == "cube"
    assert fetched.tool_set != ["c", "u", "b", "e"]


def test_patch_disjoint_fields_preserves_both():
    """PATCH with disjoint fields merges; the field not in the partial
    keeps its current stored value. This is the read-merge-write that
    must happen under the lock — otherwise concurrent patches lose one
    side."""
    s = AgentStore()
    a = s.put(
        _new(name="agent", provider="openai", model="m1", tool_set="cube"), workspace="default"
    )
    s.patch(a.id, {"model": "m2"}, workspace="default")
    fetched = s.get(a.id, workspace="default")
    assert fetched.model == "m2"
    assert fetched.tool_set == "cube"  # untouched
    s.patch(a.id, {"tool_set": "cube_extended"}, workspace="default")
    fetched = s.get(a.id, workspace="default")
    assert fetched.model == "m2"  # untouched by the second patch
    assert fetched.tool_set == "cube_extended"


def test_patch_rejects_provider_change():
    s = AgentStore()
    a = s.put(_new(name="agent", provider="openai"), workspace="default")
    import pytest

    with pytest.raises(ValueError):
        s.patch(a.id, {"provider": "anthropic"}, workspace="default")


def test_concurrent_patches_merge_under_lock():
    """Two threads each PATCH a different field many times. With the lock,
    both threads' final values land. Without the lock, the read happens
    outside any lock and one thread's final patch silently overwrites the
    other's accumulated state.
    """
    import threading

    s = AgentStore()
    a = s.put(
        _new(name="raced", provider="openai", model="m0", tool_set="cube"),
        workspace="default",
    )
    aid = a.id
    barrier = threading.Barrier(2)
    errors: list[BaseException] = []
    ITERATIONS = 8

    def worker(field: str) -> None:
        try:
            barrier.wait()
            store = AgentStore()
            for i in range(ITERATIONS):
                store.patch(aid, {field: f"{field}-{i}"}, workspace="default")
        except BaseException as e:  # noqa: BLE001
            errors.append(e)

    t1 = threading.Thread(target=worker, args=("model",))
    t2 = threading.Thread(target=worker, args=("tool_set",))
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    assert not errors, errors

    final = s.get(aid, workspace="default")
    # Both fields should reflect each thread's last write — i.e.
    # `model-{ITERATIONS-1}` and `tool_set-{ITERATIONS-1}`. Without the
    # lock, one of them is stuck at the initial value or an early value
    # because the other thread's writes invisibly clobbered it.
    assert final.model == f"model-{ITERATIONS - 1}"
    assert final.tool_set == f"tool_set-{ITERATIONS - 1}"
