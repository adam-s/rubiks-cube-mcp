"""Round-trip tests for observe.agents."""

from __future__ import annotations

import observe
from observe import agents as A


def test_save_and_get():
    a = A.save_agent(
        "default",
        name="solver",
        provider="openai",
        model="gpt-4o-mini",
        tool_set="cube",
        default_config={"max_turns": 20},
        kind="solver",
    )
    assert a.id
    fetched = A.get_agent("default", a.id)
    assert fetched.name == "solver"
    assert fetched.provider == "openai"
    assert fetched.tool_set == "cube"
    assert fetched.default_config == {"max_turns": 20}
    assert fetched.kind == "solver"


def test_update_agent_changes_only_provided_fields():
    a = A.save_agent("default", name="x", provider="openai", model="m1")
    updated = A.update_agent("default", a.id, model="m2")
    assert updated.model == "m2"
    assert updated.name == "x"
    assert updated.updated_ns >= a.updated_ns


def test_list_agents_sorted_by_updated():
    A.save_agent("default", name="a", provider="openai")
    b = A.save_agent("default", name="b", provider="openai")
    rows = A.list_agents("default")
    assert rows[0].id == b.id


def test_observe_namespace_exports():
    assert hasattr(observe, "save_agent")
    assert hasattr(observe, "Agent")


def test_tool_set_string_not_iterated_into_chars():
    """Regression: tool_set was typed as list and `list("cube")` produced
    ['c','u','b','e']. tool_set is now a single registry name string."""
    a = A.save_agent("default", name="x", provider="fake", tool_set="cube")
    fetched = A.get_agent("default", a.id)
    assert fetched.tool_set == "cube"
    assert fetched.tool_set != ["c", "u", "b", "e"]
