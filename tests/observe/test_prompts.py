"""Round-trip + version chain tests for observe.prompts."""

from __future__ import annotations

import observe
from observe import prompts as P


def test_save_and_get_round_trip():
    p = P.save_prompt("default", name="solver", body="solve the cube", tags=["v1"])
    assert p.id and p.head_version_id
    assert p.head.body == "solve the cube"
    assert p.head.version == 1
    assert p.head.parent_version_id is None

    fetched = P.get_prompt("default", p.id)
    assert fetched.id == p.id
    assert fetched.head.body == "solve the cube"
    assert fetched.head.tags == ["v1"]


def test_body_change_creates_new_version():
    head = P.save_prompt("default", name="solver", body="v1 body")
    p2 = P.save_prompt("default", id=head.id, name="solver", body="v2 body")
    assert len(p2.versions) == 2
    assert p2.head.version == 2
    assert p2.head.body == "v2 body"
    assert p2.head.parent_version_id == head.head_version_id


def test_idempotent_on_identical_body():
    head = P.save_prompt("default", name="solver", body="same")
    again = P.save_prompt("default", id=head.id, name="solver", body="same")
    assert again.head_version_id == head.head_version_id
    assert len(again.versions) == 1


def test_list_prompts_sorted_by_created_ns():
    a = P.save_prompt("default", name="A", body="a")
    b = P.save_prompt("default", name="B", body="b")
    rows = P.list_prompts("default")
    ids = [r["id"] for r in rows]
    # Newer first
    assert ids.index(b.id) < ids.index(a.id)


def test_get_version_walks_chain():
    head = P.save_prompt("default", name="x", body="one")
    v1_id = head.head_version_id
    head2 = P.save_prompt("default", id=head.id, name="x", body="two")
    v1 = P.get_version("default", head.id, v1_id)
    assert v1.body == "one"
    assert v1.version == 1
    v2 = P.get_version("default", head.id, head2.head_version_id)
    assert v2.body == "two"
    assert v2.parent_version_id == v1_id


def test_observe_namespace_exports():
    assert hasattr(observe, "save_prompt")
    assert hasattr(observe, "list_prompts")
    assert hasattr(observe, "Prompt")
    assert hasattr(observe, "PromptVersion")
