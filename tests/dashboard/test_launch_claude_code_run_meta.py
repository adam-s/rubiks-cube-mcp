"""Regression: dashboard.control's claude_code launch arm must stamp inline-
prompt provenance onto RunConfig.run_meta.

The bug: control.py's claude_code branch built RunConfig without run_meta, so
ad-hoc inline prompts launched via provider=claude_code lost the typed text —
run_start.meta had no prompt_text, and there was no other place to recover
it. The openai/fake branches already passed `run_meta=_inline_prompt_meta(...)`.

This test asserts the **control-layer** invariant directly: that the RunConfig
handed to run_claude_code carries the inline prompt. We replace run_claude_code
with a capturing stub and assert on `cfg.run_meta` from the call args, NOT on
the JSONL meta the stub itself happens to write — otherwise the test would
just be validating its own fake. Whether harness/claude_code.py then merges
cfg.run_meta into run_start.meta is a separate harness-layer invariant, with
its own coverage in tests/harness/.
"""

from __future__ import annotations

import asyncio
import time

import observe
import pytest
from dashboard import api as api_mod
from dashboard import control as control_mod
from httpx import ASGITransport, AsyncClient


@pytest.fixture(autouse=True)
def fresh_registry():
    api_mod.registry._by_id.clear()
    yield
    api_mod.registry._by_id.clear()


@pytest.fixture
def gate_on(monkeypatch):
    monkeypatch.setenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", "1")
    yield


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def _async_client() -> AsyncClient:
    from dashboard.app import app

    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _wait_for_empty_active(c: AsyncClient, timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        await asyncio.sleep(0.05)
        r = await c.get("/api/runs/active")
        if r.json() == []:
            return
    raise AssertionError("active runs did not drain in time")


def _install_capture(monkeypatch) -> dict:
    """Replace run_claude_code with a stub that records the RunConfig it was
    called with. The stub does the minimum to drain the active-runs queue
    (a run_start + run_end JSONL pair) — it does NOT mirror the real merge
    of cfg.run_meta into run_start.meta, so an assertion on the JSONL would
    be testing the stub. Tests should assert on captured["cfg"].run_meta
    directly, which is exactly what dashboard.control passed in.
    """
    captured: dict = {}

    async def _stub(cfg, *, model=None, binary="claude", wall_seconds=120.0, on_proc=None):
        captured["cfg"] = cfg
        captured["model"] = model
        # Empty meta — if the production merge in harness/claude_code.py
        # accidentally moves into here, the test still asserts on cfg.run_meta
        # and stays correct.
        run = observe.start_run(
            workspace=cfg.workspace,
            session_id=cfg.session_id,
            run_id=cfg.run_id,
            meta={"provider": "claude_code"},
        )
        run.log("run_end", status="solved", reason="stub")
        return None

    monkeypatch.setattr(control_mod, "run_claude_code", _stub)
    return captured


@pytest.mark.anyio
async def test_claude_code_inline_prompt_stamps_prompt_text(
    gate_on, isolated_data_dir, monkeypatch
):
    captured = _install_capture(monkeypatch)

    inline = "rotate U twice and stop"
    async with _async_client() as c:
        r = await c.post(
            "/api/workspaces/default/runs",
            json={
                "provider": "claude_code",
                "model": "claude-sonnet-4-6",
                "prompt_text": inline,
            },
        )
        assert r.status_code == 200, r.text
        await _wait_for_empty_active(c)

    cfg = captured["cfg"]
    # control.py is the layer under test: it MUST hand run_claude_code a
    # RunConfig whose run_meta carries the inline prompt. Asserting on
    # cfg.run_meta directly means a regression that drops the run_meta=
    # kwarg in control.py is caught regardless of what the real
    # run_claude_code does with it downstream.
    assert cfg.run_meta.get("prompt_text") == inline
    assert cfg.run_meta.get("provider") == "claude_code"
    assert cfg.run_meta.get("model") == "claude-sonnet-4-6"


@pytest.mark.anyio
async def test_claude_code_indexed_prompt_does_not_inline_body(
    gate_on, isolated_data_dir, monkeypatch
):
    """A stored prompt has its own home in the prompt store; we must NOT
    duplicate its body onto RunConfig.run_meta. The _inline_prompt_meta
    helper skips the stamp when prompt_id is set — this test guards that
    path on the claude_code branch specifically.
    """
    captured = _install_capture(monkeypatch)

    async with _async_client() as c:
        p = (
            await c.post(
                "/api/workspaces/default/prompts",
                json={"name": "stored", "body": "stored body that must not leak"},
            )
        ).json()
        r = await c.post(
            "/api/workspaces/default/runs",
            json={
                "provider": "claude_code",
                "model": "claude-sonnet-4-6",
                "prompt_id": p["id"],
            },
        )
        assert r.status_code == 200, r.text
        await _wait_for_empty_active(c)

    cfg = captured["cfg"]
    # prompt_id is on RunConfig directly (provenance), not in run_meta.
    assert cfg.prompt_id == p["id"]
    # The stored body must not leak through run_meta — _inline_prompt_meta
    # short-circuits when prompt_id is set.
    assert "prompt_text" not in cfg.run_meta
    assert "stored body" not in str(cfg.run_meta)
