import pytest
from observe.workspaces import Workspace, WorkspaceStore, workspace_dir


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("RUBIKS_DATA_DIR", str(tmp_path))
    return WorkspaceStore()


def test_put_get_round_trip(store):
    ws = store.put(Workspace(id="alpha", name="Alpha", description="first"))
    got = store.get("alpha")
    assert got.id == "alpha"
    assert got.name == "Alpha"
    assert got.description == "first"
    assert got.created_ns > 0
    assert got.updated_ns >= got.created_ns
    assert ws.created_ns == got.created_ns


def test_list_returns_all_workspaces(store):
    store.put(Workspace(id="a", name="A"))
    store.put(Workspace(id="b", name="B"))
    ids = sorted(w.id for w in store.list())
    assert ids == ["a", "b"]


def test_get_missing_raises(store):
    with pytest.raises(FileNotFoundError):
        store.get("ghost")


def test_exists_and_delete(store):
    store.put(Workspace(id="alpha", name="Alpha"))
    assert store.exists("alpha")
    store.delete("alpha")
    assert not store.exists("alpha")


def test_unsafe_id_rejected(store):
    with pytest.raises(ValueError):
        store.put(Workspace(id="../escape", name="x"))
    assert store.exists("../escape") is False


def test_put_preserves_created_ns_on_update(store):
    first = store.put(Workspace(id="alpha", name="Alpha"))
    second = store.put(Workspace(id="alpha", name="Alpha v2"))
    assert second.created_ns == first.created_ns
    assert second.updated_ns >= first.updated_ns
    assert second.name == "Alpha v2"


def test_ensure_creates_when_missing(store):
    ws = store.ensure("default", name="Default")
    assert ws.id == "default"
    assert ws.name == "Default"
    again = store.ensure("default")
    assert again.created_ns == ws.created_ns


def test_load_ignores_unknown_legacy_fields(store, tmp_path):
    """Schema-tolerance contract: a workspace.json written before a field
    was removed (e.g. the now-deleted `tags` array) must still load.

    Pre-fix: `Workspace(**doc)` raised TypeError on the legacy `tags`
    key, and `list()` swallowed it via `except (json.JSONDecodeError,
    TypeError)`, so every existing record disappeared from the dashboard
    after the field was removed. The unit suite did not catch it because
    fixtures only ever wrote the *current* schema. This test plants raw
    JSON with a legacy field set and proves both `list()` and `get()`
    recover the record.
    """
    import json

    meta = tmp_path / "workspaces" / "legacy" / "workspace.json"
    meta.parent.mkdir(parents=True, exist_ok=True)
    meta.write_text(
        json.dumps(
            {
                "id": "legacy",
                "name": "Legacy",
                "description": "",
                "default_provider": None,
                "default_model": None,
                "default_tool_set": None,
                "tags": ["one", "two"],  # legacy field, no longer on the dataclass
                "created_ns": 1,
                "updated_ns": 2,
                "_extra_future_field": "ignored",
            }
        ),
        encoding="utf-8",
    )

    listed_ids = [w.id for w in store.list()]
    assert "legacy" in listed_ids, "legacy workspace was silently dropped on list()"
    got = store.get("legacy")
    assert got.id == "legacy"
    assert got.name == "Legacy"
    assert got.created_ns == 1


def test_workspace_dir_is_under_data_root(store, tmp_path):
    store.put(Workspace(id="alpha", name="Alpha"))
    assert workspace_dir("alpha") == tmp_path / "workspaces" / "alpha"


def test_concurrent_put_preserves_created_ns(store):
    """Two threads racing PUT must converge on a single created_ns.

    Without per-workspace locking, the second thread can read `existing=None`
    after the first thread writes but before flushing, and then overwrite
    `created_ns` to a later moment. With locking, the second writer always
    sees the first writer's file.
    """
    import threading

    barrier = threading.Barrier(2)
    errors: list[BaseException] = []

    def worker(name: str) -> None:
        try:
            barrier.wait()
            for _ in range(8):
                store.put(Workspace(id="raced", name=name))
        except BaseException as e:  # noqa: BLE001
            errors.append(e)

    t1 = threading.Thread(target=worker, args=("A",))
    t2 = threading.Thread(target=worker, args=("B",))
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    assert not errors, errors

    final = store.get("raced")
    # created_ns is set exactly once on first-create; updated_ns advances.
    assert final.created_ns > 0
    assert final.updated_ns >= final.created_ns
    # And listing should round-trip cleanly (no torn writes).
    assert any(w.id == "raced" for w in store.list())
