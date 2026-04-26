"""Filesystem paths for the workspace/session/run hierarchy."""

from __future__ import annotations

import os
import re
from pathlib import Path

_SAFE_SLUG_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")


def _safe_slug(s: str) -> str:
    """Reject anything that could escape the data root or create odd dirs."""
    if not isinstance(s, str) or not s:
        raise ValueError("slug must be a non-empty string")
    if s.startswith(".") or "/" in s or "\\" in s or ".." in s or "\x00" in s:
        raise ValueError(f"unsafe slug: {s!r}")
    if not _SAFE_SLUG_RE.match(s):
        raise ValueError(f"slug does not match {_SAFE_SLUG_RE.pattern}: {s!r}")
    return s


def data_dir() -> Path:
    """Resolve the base data dir.

    Order: $RUBIKS_DATA_DIR, then $XDG_DATA_HOME/rubiks-cube-mcp,
    then ~/.local/share/rubiks-cube-mcp/. Creates if missing.
    """
    explicit = os.environ.get("RUBIKS_DATA_DIR")
    if explicit:
        d = Path(explicit)
    else:
        xdg = os.environ.get("XDG_DATA_HOME")
        base = Path(xdg) if xdg else Path.home() / ".local" / "share"
        d = base / "rubiks-cube-mcp"
    d.mkdir(parents=True, exist_ok=True)
    return d


def workspaces_root() -> Path:
    # Delegate to workspaces.py to avoid duplicating the path literal.
    from observe.workspaces import workspaces_root as _root

    return _root()


def workspace_dir(slug: str) -> Path:
    from observe.workspaces import workspace_dir as _dir

    return _dir(slug)


def session_dir(workspace: str, session_id: str) -> Path:
    p = workspace_dir(workspace) / "sessions" / _safe_slug(session_id)
    p.mkdir(parents=True, exist_ok=True)
    return p


def runs_dir(workspace: str, session_id: str) -> Path:
    p = session_dir(workspace, session_id) / "runs"
    p.mkdir(parents=True, exist_ok=True)
    return p


def run_path(workspace: str, session_id: str, run_id: str) -> Path:
    return runs_dir(workspace, session_id) / f"{_safe_slug(run_id)}.jsonl"
