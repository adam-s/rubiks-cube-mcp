"""End-to-end smoke: drive the harness runner against the in-process MCP
server with a fake provider and verify a JSONL run is written by observe."""

from __future__ import annotations

import json

import pytest
from cube import SOLVED
from harness.budget import Budget
from harness.providers.fake import scenario_perfect_solve
from harness.runner import RunConfig, Runner

from tests.harness.conftest import in_process_mcp_session

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def test_full_run_lifecycle(isolated_data_dir):
    runner = Runner(budget=Budget(cap_usd=1.0))
    cfg = RunConfig(provider=scenario_perfect_solve(scramble_seed=42, scramble_length=8))
    async with in_process_mcp_session() as session:
        result = await runner.run(cfg, session)

    assert result.is_solved is True
    assert result.run_id

    import observe

    sessions = observe.list_sessions("default")
    assert sessions
    sid = sessions[0]["session_id"]
    p = observe.run_path("default", sid, result.run_id)
    assert p.exists()
    events = [json.loads(line) for line in p.read_text().splitlines() if line.strip()]
    kinds = [e["kind"] for e in events]
    assert kinds[0] == "run_start"
    assert kinds[-1] == "run_end"
    assert "tool_call" in kinds
    ts = [e["ts_ns"] for e in events]
    assert ts == sorted(ts), "ts_ns not monotone"
    run_end = events[-1]
    assert run_end.get("status") == "solved"
    assert run_end.get("is_solved") is True
    assert run_end.get("final_facelet") == SOLVED.facelet
    apply_calls = [e for e in events if e["kind"] == "tool_call" and e.get("tool") == "apply_moves"]
    assert apply_calls
