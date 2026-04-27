"""Workspaces — top-level user containers for prompts, agents, sessions, runs.

A workspace is a real entity (not a bare slug): it carries a display name,
description, and resolution defaults (default_provider / default_model /
default_tool_set) that ad-hoc launches inherit.

On-disk layout:
    <data_root>/workspaces/<id>/workspace.json
    <data_root>/workspaces/<id>/{prompts,agents,sessions}/...

Existing on-disk projects/<id>/ trees are NOT migrated. Wipe and start fresh.
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import shutil
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterator

from observe._io import atomic_write_json
from observe.paths import _safe_slug, data_dir


# Lock acquisition timeout for per-workspace file locks. A first-create +
# atomic rename is microseconds; anything longer is a stuck process.
_LOCK_TIMEOUT_S = 5.0


@contextlib.contextmanager
def _workspace_lock(workspace_id: str) -> Iterator[None]:
    """Per-workspace exclusive file lock around read-modify-write.

    Uses fcntl.flock on a sibling `.lock` file. Polls non-blockingly so we
    can enforce a timeout (flock(2) has no native timeout on Linux/macOS).
    """
    d = workspace_dir(workspace_id)
    lock_path = d / ".workspace.lock"
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o644)
    deadline = time.monotonic() + _LOCK_TIMEOUT_S
    try:
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise TimeoutError(
                        f"workspace lock timeout: {workspace_id}"
                    )
                time.sleep(0.01)
        try:
            yield
        finally:
            with contextlib.suppress(OSError):
                fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


def workspaces_root() -> Path:
    p = data_dir() / "workspaces"
    p.mkdir(parents=True, exist_ok=True)
    return p


def workspace_dir(workspace_id: str) -> Path:
    p = workspaces_root() / _safe_slug(workspace_id)
    p.mkdir(parents=True, exist_ok=True)
    return p


def _meta_path(workspace_id: str) -> Path:
    return workspace_dir(workspace_id) / "workspace.json"


@dataclass(frozen=True)
class Workspace:
    id: str
    name: str
    description: str = ""
    default_provider: str | None = None
    default_model: str | None = None
    default_tool_set: str | None = None
    tags: list[str] = field(default_factory=list)
    created_ns: int = 0
    updated_ns: int = 0


class WorkspaceStore:
    """Global store: lists/creates/updates/deletes workspaces.

    `workspace=` kwarg is unused on this store (workspace IS the asset)
    but the AssetStore Protocol shape is preserved for symmetry.
    """

    def list(self, *, workspace: str | None = None) -> list[Workspace]:  # noqa: ARG002
        out: list[Workspace] = []
        root = workspaces_root()
        if not root.exists():
            return out
        for d in root.iterdir():
            if not d.is_dir():
                continue
            # Defense-in-depth: skip dirs whose name fails slug validation —
            # a misplaced `..weird/workspace.json` should not be loaded.
            try:
                _safe_slug(d.name)
            except ValueError:
                continue
            meta = d / "workspace.json"
            if not meta.exists():
                continue
            try:
                out.append(Workspace(**json.loads(meta.read_text("utf-8"))))
            except (json.JSONDecodeError, TypeError):
                continue
        return out

    def get(self, asset_id: str, *, workspace: str | None = None) -> Workspace:  # noqa: ARG002
        path = _meta_path(asset_id)
        if not path.exists():
            raise FileNotFoundError(f"workspace not found: {asset_id}")
        return Workspace(**json.loads(path.read_text("utf-8")))

    def put(self, asset: Workspace, *, workspace: str | None = None) -> Workspace:  # noqa: ARG002
        _safe_slug(asset.id)
        now = time.time_ns()
        path = _meta_path(asset.id)
        # Per-workspace file lock so concurrent first-create + update don't
        # both race on `existing`, dropping `created_ns` from a sibling write.
        with _workspace_lock(asset.id):
            existing = None
            if path.exists():
                try:
                    existing = Workspace(**json.loads(path.read_text("utf-8")))
                except (json.JSONDecodeError, TypeError):
                    existing = None
            merged = Workspace(
                id=asset.id,
                name=asset.name,
                description=asset.description,
                default_provider=asset.default_provider,
                default_model=asset.default_model,
                default_tool_set=asset.default_tool_set,
                tags=list(asset.tags),
                created_ns=existing.created_ns if existing else (asset.created_ns or now),
                updated_ns=now,
            )
            atomic_write_json(path, asdict(merged))
            return merged

    def delete(
        self, asset_id: str, *, workspace: str | None = None  # noqa: ARG002
    ) -> dict[str, int]:
        """Recursively delete a workspace and everything under it: sessions,
        runs, prompts, agents, the workspace.json. Returns counts of what
        was removed so the caller (and the e2e probes) can verify the
        descendants actually went away — historically this only unlinked
        workspace.json and left orphaned directories on disk that the
        list endpoint hid via the missing-meta filter, which made
        "is the workspace really gone?" untestable from the API surface.
        """
        _safe_slug(asset_id)
        d = workspaces_root() / asset_id
        counts = {"sessions": 0, "runs": 0, "prompts": 0, "agents": 0}
        if not d.exists():
            return counts
        sessions_dir = d / "sessions"
        if sessions_dir.exists():
            for sess in sessions_dir.iterdir():
                if not sess.is_dir():
                    continue
                counts["sessions"] += 1
                runs_dir = sess / "runs"
                if runs_dir.exists():
                    counts["runs"] += sum(1 for _ in runs_dir.glob("*.jsonl"))
        prompts_dir = d / "prompts"
        if prompts_dir.exists():
            counts["prompts"] = sum(1 for _ in prompts_dir.glob("*.json"))
        agents_dir = d / "agents"
        if agents_dir.exists():
            counts["agents"] = sum(1 for _ in agents_dir.glob("*.json"))
        # Per-workspace lock so a concurrent put() can't recreate
        # workspace.json mid-rmtree and leave a half-deleted state.
        with _workspace_lock(asset_id):
            shutil.rmtree(d, ignore_errors=False)
        return counts

    def exists(self, asset_id: str, *, workspace: str | None = None) -> bool:  # noqa: ARG002
        try:
            _safe_slug(asset_id)
        except ValueError:
            return False
        return _meta_path(asset_id).exists()

    def ensure(self, workspace_id: str, *, name: str | None = None) -> Workspace:
        """Get or create. Used to auto-create the `default` workspace."""
        if self.exists(workspace_id):
            return self.get(workspace_id)
        return self.put(
            Workspace(id=workspace_id, name=name or workspace_id)
        )


__all__ = [
    "Workspace",
    "WorkspaceStore",
    "workspaces_root",
    "workspace_dir",
]
