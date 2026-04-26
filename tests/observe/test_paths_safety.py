"""Regression: URL-derived slugs must be validated to prevent path traversal."""

from __future__ import annotations

import pytest

from observe import paths


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "..",
        "../etc",
        "foo/bar",
        "foo\\bar",
        ".hidden",
        "with\x00nul",
        "a" * 129,
        "has space",
        "has:colon",
    ],
)
def test_safe_slug_rejects(bad):
    with pytest.raises(ValueError):
        paths._safe_slug(bad)


def test_safe_slug_accepts_normal():
    assert paths._safe_slug("default") == "default"
    assert paths._safe_slug("proj-1_v2.x") == "proj-1_v2.x"


def test_workspace_dir_rejects_traversal(isolated_data_dir):
    with pytest.raises(ValueError):
        paths.workspace_dir("../etc")
    # Confirm no directory was created outside the data root.
    assert not (isolated_data_dir.parent / "etc").exists()


def test_session_dir_rejects_traversal(isolated_data_dir):
    with pytest.raises(ValueError):
        paths.session_dir("ok", "../escape")


def test_run_path_rejects_traversal(isolated_data_dir):
    with pytest.raises(ValueError):
        paths.run_path("ok", "ok", "../escape")


def test_workspace_list_skips_unsafe_dir(tmp_path, monkeypatch):
    """A misplaced dir whose name fails _safe_slug must be ignored."""
    monkeypatch.setenv("RUBIKS_DATA_DIR", str(tmp_path))
    import json as _json

    from observe.workspaces import Workspace, WorkspaceStore, workspaces_root

    store = WorkspaceStore()
    store.put(Workspace(id="alpha", name="Alpha"))

    weird = workspaces_root() / "..weird"
    weird.mkdir()
    (weird / "workspace.json").write_text(
        _json.dumps({"id": "..weird", "name": "x"}), encoding="utf-8"
    )

    ids = sorted(w.id for w in store.list())
    assert ids == ["alpha"]


def test_reader_list_workspaces_skips_unsafe(tmp_path, monkeypatch):
    monkeypatch.setenv("RUBIKS_DATA_DIR", str(tmp_path))
    from observe.reader import list_workspaces
    from observe.workspaces import workspaces_root

    (workspaces_root() / "ok").mkdir()
    (workspaces_root() / "..bad").mkdir()
    assert list_workspaces() == ["ok"]
