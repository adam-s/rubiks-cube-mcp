"""Tests for the workspace-wide write lock helper.

The existing `test_concurrent_put_preserves_created_ns` in test_workspaces.py
exercises the lock through `WorkspaceStore.put`. These tests pin the helper
itself so the lock's contract holds when other phases (prompts, agents,
notes, run index) start sharing it.
"""

from __future__ import annotations

import threading
import time

import pytest

from observe.locks import file_lock, workspace_write_lock


def test_file_lock_serializes_critical_section(tmp_path):
    """Two threads racing through the same file_lock cannot overlap."""
    lock_path = tmp_path / "x.lock"
    inside = []
    overlap = []

    def worker(name: str) -> None:
        with file_lock(lock_path):
            inside.append(("enter", name))
            # If the lock is broken, another thread will append before we
            # release.
            time.sleep(0.05)
            if [n for ev, n in inside if ev == "enter"][-1] != name:
                overlap.append(name)
            inside.append(("exit", name))

    t1 = threading.Thread(target=worker, args=("A",))
    t2 = threading.Thread(target=worker, args=("B",))
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    assert not overlap, overlap
    # Each worker enters and exits exactly once in matched pairs.
    assert len(inside) == 4
    assert inside[0][0] == "enter" and inside[1][0] == "exit"
    assert inside[2][0] == "enter" and inside[3][0] == "exit"


def test_file_lock_times_out(tmp_path):
    lock_path = tmp_path / "x.lock"
    held = threading.Event()
    release = threading.Event()

    def holder() -> None:
        with file_lock(lock_path):
            held.set()
            release.wait(timeout=2.0)

    t = threading.Thread(target=holder)
    t.start()
    held.wait(timeout=1.0)
    with pytest.raises(TimeoutError):
        with file_lock(lock_path, timeout_s=0.1):
            pass
    release.set()
    t.join()


def test_workspace_delete_serializes_against_asset_write(tmp_path, monkeypatch):
    """The dangerous case: workspace delete and asset writes must share
    the same lock, otherwise an asset write can recreate directories
    underneath an in-progress rmtree (CC-1 in the refactor plan).

    Without per-workspace lock unification, this test deadlocks or races —
    a prompt write would either start while delete was mid-rmtree (and
    recreate `prompts/`) or finish a write the delete then erases. Both
    paths leave a half-deleted workspace.
    """
    monkeypatch.setenv("RUBIKS_DATA_DIR", str(tmp_path))
    import threading

    from observe.prompts import PromptStore, make_prompt_input
    from observe.workspaces import Workspace, WorkspaceStore

    store = WorkspaceStore()
    store.put(Workspace(id="raced-del", name="raced-del"))

    write_done = threading.Event()
    delete_done = threading.Event()
    errors: list[BaseException] = []

    # Asset writer holds the workspace lock for ~50ms.
    def writer() -> None:
        try:
            for i in range(8):
                PromptStore().put(
                    make_prompt_input(name="p", body=f"v{i}"),
                    workspace="raced-del",
                )
            write_done.set()
        except BaseException as e:  # noqa: BLE001
            errors.append(e)

    # Delete tries to rmtree the same workspace concurrently.
    def deleter() -> None:
        try:
            # Small delay so the writer has acquired the lock first; the
            # deleter must wait, not race.
            time.sleep(0.005)
            store.delete("raced-del")
            delete_done.set()
        except BaseException as e:  # noqa: BLE001
            errors.append(e)

    t1 = threading.Thread(target=writer)
    t2 = threading.Thread(target=deleter)
    t1.start()
    t2.start()
    t1.join(timeout=10)
    t2.join(timeout=10)
    assert not errors, errors
    assert write_done.is_set()
    assert delete_done.is_set()

    # Final state must be coherent: either nothing exists (delete won the
    # race after writer finished) — which is the correct outcome since
    # the delete was issued. The workspace dir must NOT exist with
    # half-deleted contents (e.g. prompts/ resurrected by a write that
    # ran during rmtree).
    from observe.workspaces import workspace_dir, workspaces_root

    if workspaces_root().exists():
        raced_dir = workspaces_root() / "raced-del"
        if raced_dir.exists():
            # If the dir still exists, the writer must have finished AFTER
            # the deleter — meaning the writer recreated `prompts/` etc.
            # That's the lock-mismatch failure mode this test is built to
            # surface.
            children = sorted(p.name for p in raced_dir.iterdir())
            raise AssertionError(
                f"workspace dir survived delete with children: {children}"
            )


def test_workspace_write_lock_serializes_per_workspace(tmp_path, monkeypatch):
    """Same workspace id → mutually exclusive. Different ids → independent."""
    monkeypatch.setenv("RUBIKS_DATA_DIR", str(tmp_path))

    same_overlap = []
    different_concurrent = threading.Event()

    def lock_same(name: str) -> None:
        with workspace_write_lock("ws"):
            t = ("enter", name, time.monotonic())
            same_overlap.append(t)
            time.sleep(0.05)
            same_overlap.append(("exit", name, time.monotonic()))

    t1 = threading.Thread(target=lock_same, args=("A",))
    t2 = threading.Thread(target=lock_same, args=("B",))
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    # Sequence must be A-enter, A-exit, B-enter, B-exit (or with names
    # swapped). No interleaving.
    assert len(same_overlap) == 4
    assert same_overlap[0][0] == "enter" and same_overlap[1][0] == "exit"
    assert same_overlap[0][1] == same_overlap[1][1]
    assert same_overlap[2][0] == "enter" and same_overlap[3][0] == "exit"
    assert same_overlap[2][1] == same_overlap[3][1]

    # Different workspaces should NOT block each other.
    held_a = threading.Event()
    release_a = threading.Event()

    def hold_a() -> None:
        with workspace_write_lock("alpha"):
            held_a.set()
            release_a.wait(timeout=2.0)

    ta = threading.Thread(target=hold_a)
    ta.start()
    held_a.wait(timeout=1.0)
    # Now acquire a different workspace's lock; should succeed quickly.
    start = time.monotonic()
    with workspace_write_lock("beta"):
        elapsed = time.monotonic() - start
        different_concurrent.set()
    assert elapsed < 0.2, f"distinct workspace locks blocked: {elapsed:.3f}s"
    release_a.set()
    ta.join()
