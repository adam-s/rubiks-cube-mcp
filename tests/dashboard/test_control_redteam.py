"""Regression tests for red-team findings #3, #4, #5, #9 in control.py."""

from __future__ import annotations

import asyncio
import time

import pytest
from dashboard import control as ctl
from dashboard.control import LaunchSpec, RunHandle, RunRegistry

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class _FakeReader:
    async def readline(self) -> bytes:
        await asyncio.sleep(60)
        return b""

    async def read(self, n: int = -1) -> bytes:
        await asyncio.sleep(60)
        return b""


class _FakeProc:
    def __init__(self) -> None:
        self.terminated = False
        self.stdout = _FakeReader()
        self.stderr = _FakeReader()
        self.returncode = 0

    async def wait(self) -> int:
        return 0

    def terminate(self) -> None:
        self.terminated = True

    def kill(self) -> None:
        pass


async def test_sweep_cancel_combo0_does_not_terminate_combo1(monkeypatch, isolated_data_dir):
    """Finding #3: late-binding closure. Cancelling combo[0] must terminate
    only combo[0]'s subprocess, not combo[1]'s."""
    procs: list[_FakeProc] = []

    async def _fake_run_claude_code(cfg, *, model=None, wall_seconds=120.0, on_proc=None):
        proc = _FakeProc()
        procs.append(proc)
        if on_proc is not None:
            on_proc(proc)
        # Block until cancelled.
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            raise

    monkeypatch.setattr(ctl, "run_claude_code", _fake_run_claude_code)

    registry = RunRegistry()
    spec = LaunchSpec(
        workspace="default",
        provider="claude_code",
        model="m0",
        prompt_text="solve",
        axes={"model": ["a", "b"]},
    )
    out = await ctl.launch(spec, registry=registry)
    assert len(out) == 2
    # Wait for both subprocesses to register.
    for _ in range(50):
        if len(procs) == 2:
            break
        await asyncio.sleep(0.02)
    assert len(procs) == 2

    # Cancel combo[0] only.
    await registry.cancel(out[0]["run_id"])
    await asyncio.sleep(0.05)
    assert procs[0].terminated is True
    assert procs[1].terminated is False
    # Cleanup.
    await registry.cancel(out[1]["run_id"])


async def test_sweep_combo_threaded_to_claude_code_model(monkeypatch, isolated_data_dir):
    """Finding #4: axes={'model': [...]} must change the model passed into
    run_claude_code, not be silently ignored on the claude_code path."""
    seen_models: list[str | None] = []

    async def _fake_run_claude_code(cfg, *, model=None, wall_seconds=120.0, on_proc=None):
        seen_models.append(model)
        await asyncio.sleep(60)

    monkeypatch.setattr(ctl, "run_claude_code", _fake_run_claude_code)

    registry = RunRegistry()
    spec = LaunchSpec(
        workspace="default",
        provider="claude_code",
        model="default-m",
        prompt_text="solve",
        axes={"model": ["haiku", "opus"]},
    )
    out = await ctl.launch(spec, registry=registry)
    for _ in range(50):
        if len(seen_models) == 2:
            break
        await asyncio.sleep(0.02)
    assert sorted(m for m in seen_models if m is not None) == ["haiku", "opus"]
    for row in out:
        await registry.cancel(row["run_id"])


async def test_cancel_descendants_no_race(isolated_data_dir):
    """Finding #5: cancel_descendants snapshots-then-cancels under the lock."""
    registry = RunRegistry()

    parent_id = "parent-1"
    parent_task = asyncio.create_task(asyncio.sleep(60))
    parent = RunHandle(
        run_id=parent_id,
        workspace="default",
        session_id="sess",
        kind="fake",
        task=parent_task,
        started_ns=time.time_ns(),
    )
    await registry.register(parent)

    n = 20
    child_tasks: list[asyncio.Task] = []
    child_ids: list[str] = []
    for i in range(n):
        rid = f"child-{i}"

        async def _child(_i=i):
            await asyncio.sleep(0.001 * _i)

        ct = asyncio.create_task(_child())
        child_tasks.append(ct)
        child_ids.append(rid)
        h = RunHandle(
            run_id=rid,
            workspace="default",
            session_id="sess",
            kind="fake",
            task=ct,
            parent_run_id=parent_id,
            started_ns=time.time_ns(),
        )
        await registry.register(h)

    # Mid-flight cancel.
    cancelled = await registry.cancel_descendants(parent_id)
    # The returned ids must be a subset of registered children — but subset
    # alone is satisfied by an empty list, so it doesn't witness behavior.
    # The real invariant: after cancel_descendants returns, every child task
    # is .done() — either we cancelled it or it raced to completion before
    # the snapshot. A no-op implementation that returns [] without cancelling
    # the long-sleeping children would leave them undone and fail this.
    assert set(cancelled).issubset(set(child_ids))
    for ct, rid in zip(child_tasks, child_ids, strict=True):
        assert ct.done(), f"child {rid} survived cancel_descendants"
    parent_task.cancel()
    for t in child_tasks:
        if not t.done():
            t.cancel()
            try:
                await t
            except (asyncio.CancelledError, Exception):
                pass


async def test_claude_code_slow_start_cancel_terminates(monkeypatch, isolated_data_dir):
    """Finding #9: even if the subprocess takes >1s to materialize, external
    cancel must reach terminate(). We verify by starting the subprocess after
    a delay; the on_proc hook (not _watch_proc polling) is the mechanism."""
    proc_box: dict = {}

    async def _fake_run_claude_code(cfg, *, model=None, wall_seconds=120.0, on_proc=None):
        await asyncio.sleep(0.3)
        proc = _FakeProc()
        proc_box["proc"] = proc
        if on_proc is not None:
            on_proc(proc)
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            raise

    monkeypatch.setattr(ctl, "run_claude_code", _fake_run_claude_code)

    registry = RunRegistry()
    spec = LaunchSpec(
        workspace="default",
        provider="claude_code",
        model="m",
        prompt_text="solve",
    )
    out = await ctl.launch(spec, registry=registry)
    rid = out[0]["run_id"]
    # Wait for the subprocess to materialize past the delay.
    for _ in range(100):
        if "proc" in proc_box:
            break
        await asyncio.sleep(0.02)
    assert "proc" in proc_box
    # Give on_proc a tick to wire the proc onto the handle.
    await asyncio.sleep(0.05)
    await registry.cancel(rid)
    assert proc_box["proc"].terminated is True


async def test_active_safe_under_concurrent_unregister():
    """active()/snapshot() must not raise during concurrent unregister.

    Regression for finding #7: iterating `_by_id` without snapshotting
    raised `RuntimeError: dictionary changed size during iteration`.
    """
    reg = RunRegistry()

    async def make_handle(rid: str) -> RunHandle:
        async def _noop() -> None:
            return None

        task = asyncio.create_task(_noop())
        await task
        return RunHandle(
            run_id=rid,
            workspace="default",
            session_id="s",
            kind="fake",
            task=task,
        )

    handles = [await make_handle(f"r{i}") for i in range(200)]
    for h in handles:
        await reg.register(h)

    async def churn() -> None:
        for h in handles:
            await reg.unregister(h.run_id)
            await asyncio.sleep(0)

    async def reader() -> None:
        for _ in range(200):
            # Both call sites that previously iterated unsafely.
            reg.active()
            [h for h in reg.snapshot() if h.parent_run_id is None]
            await asyncio.sleep(0)

    await asyncio.gather(churn(), reader())
