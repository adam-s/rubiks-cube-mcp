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
