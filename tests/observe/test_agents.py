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
