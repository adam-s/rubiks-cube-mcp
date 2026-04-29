"""Round-trip + version chain tests for observe.prompts (PromptStore shape)."""

from __future__ import annotations

import observe
from observe.prompts import PromptStore, get_version, make_prompt_input


def _save(workspace: str, **kwargs):
    return PromptStore().put(make_prompt_input(**kwargs), workspace=workspace)


def test_save_and_get_round_trip():
    p = _save("default", name="solver", body="solve the cube")
    assert p.id and p.head_version_id
    assert p.head.body == "solve the cube"
    assert p.head.version == 1
    assert p.head.parent_version_id is None

    fetched = PromptStore().get(p.id, workspace="default")
    assert fetched.id == p.id
    assert fetched.head.body == "solve the cube"


def test_body_change_creates_new_version():
    head = _save("default", name="solver", body="v1 body")
    p2 = _save("default", id=head.id, name="solver", body="v2 body")
    assert len(p2.versions) == 2
    assert p2.head.version == 2
    assert p2.head.body == "v2 body"
    assert p2.head.parent_version_id == head.head_version_id


def test_idempotent_on_identical_body():
    head = _save("default", name="solver", body="same")
    again = _save("default", id=head.id, name="solver", body="same")
    assert again.head_version_id == head.head_version_id
    assert len(again.versions) == 1


def test_list_prompts_sorted_by_created_ns():
    a = _save("default", name="A", body="a")
    b = _save("default", name="B", body="b")
    rows = PromptStore().list(workspace="default")
    ids = [r["id"] for r in rows]
    # Newer first
    assert ids.index(b.id) < ids.index(a.id)


def test_get_version_walks_chain():
    head = _save("default", name="x", body="one")
    v1_id = head.head_version_id
    head2 = _save("default", id=head.id, name="x", body="two")
    v1 = get_version("default", head.id, v1_id)
    assert v1.body == "one"
    assert v1.version == 1
    v2 = get_version("default", head.id, head2.head_version_id)
    assert v2.body == "two"
    assert v2.parent_version_id == v1_id


def test_delete_and_exists():
    p = _save("default", name="trash", body="bye")
    s = PromptStore()
    assert s.exists(p.id, workspace="default") is True
    s.delete(p.id, workspace="default")
    assert s.exists(p.id, workspace="default") is False


def test_load_ignores_unknown_legacy_fields_on_versions():
    """Schema-tolerance contract: a prompt JSON written before a
    `PromptVersion` field was removed (e.g. the now-deleted `tags`
    array) must still load.

    Pre-fix: `_doc_to_prompt` did `PromptVersion(**v)` and any legacy
    key — most recently `tags` — raised TypeError, which propagated as
    a 500 from `GET /api/workspaces/<ws>/prompts`. The unit suite did
    not catch it because fixtures only ever wrote the current schema.
    This test plants raw JSON with a legacy field on a version dict
    and proves `get()` and `list()` recover it.
    """
    import json
    from pathlib import Path

    from observe.paths import workspace_dir

    pdir = Path(workspace_dir("default")) / "prompts"
    pdir.mkdir(parents=True, exist_ok=True)
    raw = {
        "id": "p-legacy",
        "name": "legacy",
        "head_version_id": "v1",
        "versions": [
            {
                "id": "v1",
                "name": "legacy",
                "body": "...",
                "variables": [],
                "version": 1,
                "parent_version_id": None,
                "created_ns": 100,
                "tags": ["foo", "bar"],  # legacy field
                "_future": "ignored",  # forward-compat field
            }
        ],
    }
    (pdir / "p-legacy.json").write_text(json.dumps(raw), encoding="utf-8")

    store = PromptStore()
    listed = [p["id"] for p in store.list(workspace="default")]
    assert "p-legacy" in listed, "legacy prompt was silently dropped on list()"
    got = store.get("p-legacy", workspace="default")
    assert got.head.body == "..."
    assert got.head.version == 1


def test_observe_namespace_exports():
    assert hasattr(observe, "PromptStore")
    assert hasattr(observe, "Prompt")
    assert hasattr(observe, "PromptVersion")
    assert hasattr(observe, "prompt_store")


def test_concurrent_version_appends_all_land():
    """Two threads each append a sequence of versions to the same prompt.
    With the workspace write lock every version must land — without it,
    two threads reading the same pre-write file produce one append that
    silently overwrites the other.
    """
    import threading

    head = _save("default", name="raced", body="v0")
    pid = head.id
    APPENDS_PER_THREAD = 6
    barrier = threading.Barrier(2)
    errors: list[BaseException] = []

    def worker(tag: str) -> None:
        try:
            barrier.wait()
            store = PromptStore()
            for i in range(APPENDS_PER_THREAD):
                store.put(
                    make_prompt_input(
                        id=pid,
                        name="raced",
                        body=f"{tag}-body-{i}",
                    ),
                    workspace="default",
                )
        except BaseException as e:  # noqa: BLE001
            errors.append(e)

    t1 = threading.Thread(target=worker, args=("A",))
    t2 = threading.Thread(target=worker, args=("B",))
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    assert not errors, errors

    final = PromptStore().get(pid, workspace="default")
    # 1 initial + 2 * APPENDS_PER_THREAD distinct bodies. All distinct →
    # all landed (idempotency only collapses identical body+name).
    assert len(final.versions) == 1 + 2 * APPENDS_PER_THREAD
    # Versions are monotonic by `version` number; no duplicates.
    nums = [v.version for v in final.versions]
    assert nums == sorted(nums)
    assert len(set(nums)) == len(nums)
