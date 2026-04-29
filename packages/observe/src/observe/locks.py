"""Process-level file locks for workspace-scoped read-modify-write.

The pattern was lifted out of `observe.workspaces._workspace_lock` so other
asset stores (prompts, agents, notes, run index) can share it. See
`docs/temp/state.md` and the refactor plan's CC-1 for the lock model.

Lock model (CC-1): all mutations under a workspace take a single per-
workspace exclusive lock. This serializes every asset write against every
other asset write AND against workspace delete — so the rmtree-vs-recreate
race is impossible by construction.

For ordering across multiple workspaces (no caller needs this today): acquire
by `workspace_id` lexical order to avoid deadlocks.
"""

from __future__ import annotations

import contextlib
import fcntl
import os
import time
from collections.abc import Iterator
from pathlib import Path

# Lock acquisition timeout. A first-create + atomic rename is microseconds;
# anything longer is a stuck process.
_LOCK_TIMEOUT_S = 5.0


@contextlib.contextmanager
def file_lock(lock_path: Path, timeout_s: float = _LOCK_TIMEOUT_S) -> Iterator[None]:
    """Exclusive `fcntl.flock` on `lock_path`.

    Polls non-blockingly so we can enforce a timeout — flock(2) has no native
    timeout on Linux/macOS. Creates the parent directory and the lock file
    if needed.
    """
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o644)
    deadline = time.monotonic() + timeout_s
    try:
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError as err:
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"file lock timeout: {lock_path}") from err
                time.sleep(0.01)
        try:
            yield
        finally:
            with contextlib.suppress(OSError):
                fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


@contextlib.contextmanager
def workspace_write_lock(workspace_id: str, timeout_s: float = _LOCK_TIMEOUT_S) -> Iterator[None]:
    """Per-workspace exclusive lock around all read-modify-write paths.

    Acquired by: workspace meta put/delete, prompt put/delete, agent
    put/delete, notes scalar PUT, notes comment append/delete, run index
    upsert/delete.
    """
    # Lazy import: workspaces.py imports `workspace_write_lock` from here,
    # so module-level import would cycle.
    from observe.workspaces import workspace_dir

    lock_path = workspace_dir(workspace_id) / ".workspace.lock"
    with file_lock(lock_path, timeout_s):
        yield


__all__ = ["file_lock", "workspace_write_lock"]
