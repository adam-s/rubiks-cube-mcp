"""Finding #7: stderr_task is awaited (not just cancelled) on the timeout
and 2s-wait paths so we don't leak 'Task was destroyed but it is pending'."""

from __future__ import annotations

import asyncio
import warnings

import pytest
from harness import claude_code
from harness.runner import RunConfig

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class _BlockReader:
    async def readline(self) -> bytes:
        await asyncio.sleep(60)
        return b""

    async def read(self, n: int = -1) -> bytes:
        await asyncio.sleep(60)
        return b""


class _BlockProc:
    returncode = 0

    def __init__(self) -> None:
        self.stdout = _BlockReader()
        self.stderr = _BlockReader()

    async def wait(self) -> int:
        await asyncio.sleep(0)
        return 0

    def terminate(self) -> None:
        pass

    def kill(self) -> None:
        pass


async def test_wallclock_timeout_does_not_leak_stderr_task(monkeypatch, isolated_data_dir):
    proc = _BlockProc()

    async def _fake(*a, **kw):
        return proc

    monkeypatch.setattr(asyncio, "create_subprocess_exec", _fake)

    cfg = RunConfig(prompt="solve", workspace="default")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        result = await claude_code.run_claude_code(cfg, wall_seconds=0.05)
    leaked = [
        w for w in caught
        if "Task was destroyed but it is pending" in str(w.message)
    ]
    assert not leaked, f"leaked tasks: {[str(w.message) for w in leaked]}"
    assert result.status in {"timeout", "error"}
