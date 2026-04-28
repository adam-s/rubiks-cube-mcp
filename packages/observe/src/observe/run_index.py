"""Per-workspace materialized run index for the dashboard's recent-runs view.

Today's `/api/workspaces/{ws}/runs/recent` walks every session and replays
every run's JSONL to compute a summary entry — O(all runs) per request.
This module materializes a single `<workspace>/runs.index.json` keyed by
run_id; reads become O(1) load + sort + slice, mutations are atomic
under the workspace write lock.

Reconciliation: any time the index could go stale (crash mid-update,
manual edits, post-hoc JSONL rewrites), `rebuild` regenerates the index
from disk. Triggered on startup if the index is missing or a
`.runs.index.dirty` marker exists.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from observe._io import atomic_write_json
from observe.locks import workspace_write_lock
from observe.paths import workspace_dir


def _index_path(workspace: str) -> Path:
    return workspace_dir(workspace) / "runs.index.json"


def _dirty_marker(workspace: str) -> Path:
    return workspace_dir(workspace) / ".runs.index.dirty"


def read_index(workspace: str) -> dict[str, dict[str, Any]]:
    """Read the keyed index. Returns `{run_id: entry}` or `{}` if missing
    or unparseable.
    """
    p = _index_path(workspace)
    if not p.exists():
        return {}
    try:
        doc = json.loads(p.read_text("utf-8"))
    except json.JSONDecodeError:
        return {}
    if not isinstance(doc, dict):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for k, v in doc.items():
        if isinstance(k, str) and isinstance(v, dict):
            out[k] = v
    return out


def upsert(workspace: str, entry: dict[str, Any]) -> None:
    """Insert or replace an entry by `entry["run_id"]`. Atomic under the
    workspace write lock.

    The dirty marker is written *before* the index is mutated and removed
    *after* the rename succeeds. A crash between the marker and the
    rename is detected at startup; reconcile rebuilds from disk.
    """
    rid = entry.get("run_id")
    if not rid:
        raise ValueError("entry missing run_id")
    marker = _dirty_marker(workspace)
    with workspace_write_lock(workspace):
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.touch()
        cur = read_index(workspace)
        cur[rid] = entry
        atomic_write_json(_index_path(workspace), cur)
        try:
            marker.unlink()
        except FileNotFoundError:
            pass


def remove(workspace: str, run_id: str) -> None:
    """Drop an entry by run_id. No-op if absent."""
    marker = _dirty_marker(workspace)
    with workspace_write_lock(workspace):
        cur = read_index(workspace)
        if run_id not in cur:
            return
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.touch()
        cur.pop(run_id, None)
        atomic_write_json(_index_path(workspace), cur)
        try:
            marker.unlink()
        except FileNotFoundError:
            pass


def recent(workspace: str, limit: int = 50) -> list[dict[str, Any]]:
    """Sorted recent-runs entries, newest first by `started_ns`."""
    cur = read_index(workspace)
    out = list(cur.values())
    out.sort(key=lambda r: r.get("started_ns") or 0, reverse=True)
    return out[: max(0, int(limit))]


def is_dirty(workspace: str) -> bool:
    return _dirty_marker(workspace).exists()


def rebuild(workspace: str) -> dict[str, dict[str, Any]]:
    """Scan all session JSONLs under the workspace and regenerate the
    index from scratch. Used on startup when the index is missing or the
    dirty marker is set.

    Imported lazily inside the function to avoid a `reader → run_index`
    cycle.
    """
    from observe import reader

    rebuilt: dict[str, dict[str, Any]] = {}
    sroot = workspace_dir(workspace) / "sessions"
    if sroot.exists():
        for sdir in sroot.iterdir():
            if not sdir.is_dir():
                continue
            sid = sdir.name
            rdir = sdir / "runs"
            if not rdir.exists():
                continue
            for p in rdir.glob("*.jsonl"):
                rid = p.stem
                summary = reader._summarize(p)
                rebuilt[rid] = {
                    **summary,
                    "session_id": sid,
                    "workspace": workspace,
                }
    with workspace_write_lock(workspace):
        atomic_write_json(_index_path(workspace), rebuilt)
        try:
            _dirty_marker(workspace).unlink()
        except FileNotFoundError:
            pass
    return rebuilt


def _disk_run_ids(workspace: str) -> set[str]:
    """Cheap directory scan: every `<run_id>.jsonl` under
    `<workspace>/sessions/*/runs/`. No content read, just `glob` per
    session. Used by `reconcile_on_startup` for drift detection.
    """
    out: set[str] = set()
    sroot = workspace_dir(workspace) / "sessions"
    if not sroot.exists():
        return out
    for sdir in sroot.iterdir():
        if not sdir.is_dir():
            continue
        rdir = sdir / "runs"
        if not rdir.exists():
            continue
        for p in rdir.glob("*.jsonl"):
            out.add(p.stem)
    return out


def reconcile_on_startup(workspace: str) -> bool:
    """Rebuild the index if it's missing, dirty, or drifted from disk.
    Returns True if a rebuild happened.

    Three trigger conditions:
    - Index file missing — first-ever read of this workspace.
    - `.runs.index.dirty` marker present — a previous mutation crashed
      mid-update.
    - Drift: a run JSONL exists on disk but isn't in the index. A process
      can die AFTER a run's terminal event has been written but BEFORE
      `RunService._wrapped`'s finally block calls `upsert` — neither the
      missing-file check nor the dirty marker covers that window. The
      drift check closes it: on the next read, we notice the unindexed
      JSONL and rebuild.
    """
    if not _index_path(workspace).exists() or is_dirty(workspace):
        rebuild(workspace)
        return True
    indexed = set(read_index(workspace).keys())
    on_disk = _disk_run_ids(workspace)
    # Drift: any JSONL on disk that the index doesn't know about. The
    # reverse case (indexed run id whose JSONL has been deleted out of
    # band) is rare and recoverable on the next legitimate mutation, so
    # we don't trigger a rebuild for it here.
    if on_disk - indexed:
        rebuild(workspace)
        return True
    return False


__all__ = [
    "is_dirty",
    "read_index",
    "rebuild",
    "recent",
    "reconcile_on_startup",
    "remove",
    "upsert",
]
