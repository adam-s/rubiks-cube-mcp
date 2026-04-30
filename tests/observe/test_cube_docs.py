"""Tests for the `${include:...}` resolver against `docs/rubiks/`."""

from __future__ import annotations

import pytest
from observe import cube_docs


def test_docs_root_resolves():
    root = cube_docs.docs_root()
    assert root.is_dir()
    assert root.name == "rubiks"
    assert (root / "shared").is_dir() or (root / "cube-representations.md").is_file()


def test_read_existing_file():
    body = cube_docs.read("cube-representations.md")
    assert isinstance(body, str)
    assert "Cube Representations" in body
    assert not body.endswith("\n\n")


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "/etc/passwd",
        "../../../etc/passwd",
        "shared/../../../etc/passwd",
        "a/../b",
    ],
)
def test_read_rejects_unsafe(bad):
    with pytest.raises(cube_docs.IncludeError):
        cube_docs.read(bad)


def test_read_missing_file():
    with pytest.raises(cube_docs.IncludeError):
        cube_docs.read("does-not-exist.md")


def test_expand_passthrough_when_no_markers():
    body = "plain text with no includes"
    assert cube_docs.expand(body) == body


def test_expand_substitutes_marker():
    body = "Before\n${include:cube-representations.md}\nAfter"
    out = cube_docs.expand(body)
    assert "Before\n" in out
    assert "Cube Representations" in out
    assert "\nAfter" in out
    assert "${include:" not in out


def test_expand_recursive(tmp_path, monkeypatch):
    """A file that itself contains an include should expand recursively."""
    fake_root = tmp_path / "docs" / "rubiks"
    fake_root.mkdir(parents=True)
    (fake_root / "leaf.md").write_text("LEAF", encoding="utf-8")
    (fake_root / "branch.md").write_text(
        "branch:${include:leaf.md}", encoding="utf-8"
    )
    monkeypatch.setattr(cube_docs, "docs_root", lambda: fake_root)

    out = cube_docs.expand("trunk:${include:branch.md}")
    assert out == "trunk:branch:LEAF"


def test_expand_depth_cap(tmp_path, monkeypatch):
    fake_root = tmp_path / "docs" / "rubiks"
    fake_root.mkdir(parents=True)
    (fake_root / "loop.md").write_text("${include:loop.md}", encoding="utf-8")
    monkeypatch.setattr(cube_docs, "docs_root", lambda: fake_root)

    with pytest.raises(cube_docs.IncludeError):
        cube_docs.expand("${include:loop.md}")


def test_include_re_pattern():
    s = "a ${include:foo.md} b ${include:bar/baz.md} c"
    matches = cube_docs.INCLUDE_RE.findall(s)
    assert matches == ["foo.md", "bar/baz.md"]
