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


def test_workspace_dir_is_under_data_root(store, tmp_path):
    store.put(Workspace(id="alpha", name="Alpha"))
    assert workspace_dir("alpha") == tmp_path / "workspaces" / "alpha"
