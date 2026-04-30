import pytest
from cube import SOLVED
from harness.budget import Budget
from harness.providers import ProviderResponse
from harness.providers.fake import (
    FakeProvider,
    scenario_flail_then_quit,
    scenario_perfect_solve,
    scenario_use_hint,
)
from harness.runner import RunConfig, Runner

from .conftest import in_process_mcp_session

pytestmark = pytest.mark.anyio


async def test_runner_perfect_solve_happy_path():
    runner = Runner(budget=Budget(cap_usd=1.0))
    cfg = RunConfig(provider=scenario_perfect_solve(scramble_seed=42, scramble_length=10))
    async with in_process_mcp_session() as session:
        result = await runner.run(cfg, session)
    assert result.status == "solved"
    assert result.is_solved is True
    assert result.final_facelet == SOLVED.facelet
    assert result.run_id is not None
    assert result.spent_usd == 0.0


async def test_runner_use_hint_marks_cheated():
    """solve_hint is forbidden; if the agent uses it and lands on SOLVED, the
    run is recorded as 'cheated' and is_solved is False."""
    runner = Runner(budget=Budget(cap_usd=1.0))
    cfg = RunConfig(provider=scenario_use_hint(scramble_seed=42, scramble_length=8))
    async with in_process_mcp_session() as session:
        result = await runner.run(cfg, session)
    assert result.status == "cheated"
    assert result.is_solved is False
    assert result.final_facelet == "U" * 9 + "R" * 9 + "F" * 9 + "D" * 9 + "L" * 9 + "B" * 9


async def test_runner_flail_ends_abandoned():
    runner = Runner(budget=Budget(cap_usd=1.0))
    cfg = RunConfig(provider=scenario_flail_then_quit(turns=3, seed=0))
    async with in_process_mcp_session() as session:
        result = await runner.run(cfg, session)
    assert result.status == "abandoned"
    assert result.is_solved is False


async def test_runner_max_turns_hit():
    """Provider keeps applying R every turn — cube never solved, never ends."""
    script = [
        ProviderResponse(
            tool_calls=[{"name": "apply_moves", "args": {"moves": "R U"}, "id": f"toolu_{i}"}],
            stop_reason="tool_use",
            in_tokens=10,
            out_tokens=5,
        )
        for i in range(5)
    ]
    runner = Runner(budget=Budget(cap_usd=1.0))
    cfg = RunConfig(provider=FakeProvider(script), max_turns=5)
    async with in_process_mcp_session() as session:
        result = await runner.run(cfg, session)
    assert result.status == "max_turns"
    assert result.turns == 5
    assert result.is_solved is False


async def test_runner_budget_exceeded_mid_run():
    expensive = ProviderResponse(
        tool_calls=[{"name": "scramble", "args": {"length": 5}, "id": "toolu_e"}],
        stop_reason="tool_use",
        in_tokens=1_000_000,
        out_tokens=1_000_000,
    )
    runner = Runner(budget=Budget(cap_usd=0.01))
    cfg = RunConfig(
        provider=FakeProvider([expensive]),
        max_turns=5,
        pricing_key="claude-haiku-4-5",
    )
    async with in_process_mcp_session() as session:
        result = await runner.run(cfg, session)
    assert result.status == "budget_exceeded"
    assert result.error is not None


async def test_runner_no_active_run_safety():
    """Provider returns end_turn immediately with no tool calls.

    A run that emits zero tool calls must never be marked is_solved=true
    even though the cube starts at SOLVED — `was_scrambled` is the gate
    that prevents downstream summaries from counting trivially-solved
    cubes as wins. Mutation testing showed that dropping `was_scrambled`
    from runner.py's `is_solved = ...` line survived without this
    assertion (status='abandoned' alone doesn't witness the gate).
    """
    script = [
        ProviderResponse(text="nope.", stop_reason="end_turn", in_tokens=1, out_tokens=1),
    ]
    runner = Runner(budget=Budget(cap_usd=1.0))
    cfg = RunConfig(provider=FakeProvider(script))
    async with in_process_mcp_session() as session:
        result = await runner.run(cfg, session)
    assert result.status in ("abandoned",)
    assert result.is_solved is False
    # Runner now always mints a run id up front (harness owns the lifecycle).
    assert result.run_id is not None


async def test_run_many_perfect_solves():
    runner = Runner(budget=Budget(cap_usd=1.0))
    for seed in (1, 2, 3):
        cfg = RunConfig(provider=scenario_perfect_solve(scramble_seed=seed, scramble_length=6))
        async with in_process_mcp_session() as session:
            result = await runner.run(cfg, session)
        assert result.status == "solved"


async def test_runner_cancellation_sets_cancelled_status():
    """Cancelling the asyncio task mid-run records status='cancelled' to JSONL."""
    import asyncio as _asyncio

    import observe

    class _SlowProvider:
        name = "slow"

        async def query(self, system, messages, tools):
            await _asyncio.sleep(60)
            raise AssertionError("should have been cancelled")

    runner = Runner(budget=Budget(cap_usd=1.0))
    cfg = RunConfig(provider=_SlowProvider(), max_turns=3)

    async def _drive():
        async with in_process_mcp_session() as session:
            await runner.run(cfg, session)

    task = _asyncio.create_task(_drive())
    await _asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(_asyncio.CancelledError):
        await task

    sessions = observe.list_sessions("default")
    assert sessions
    found = False
    for s in sessions:
        for r in observe.list_runs("default", s["session_id"]):
            if r["status"] == "cancelled":
                found = True
    assert found, "expected a run with status='cancelled' on disk"


async def test_run_config_provenance_fields_round_trip_to_meta():
    import observe

    runner = Runner(budget=Budget(cap_usd=1.0))
    cfg = RunConfig(
        provider=scenario_perfect_solve(scramble_seed=1, scramble_length=4),
        prompt_id="p-1",
        prompt_version_id="pv-1",
        agent_id="a-1",
        parent_run_id="parent-1",
        sweep_id="sw-1",
    )
    async with in_process_mcp_session() as session:
        result = await runner.run(cfg, session)
    sessions = observe.list_sessions("default")
    for s in sessions:
        for r in observe.list_runs("default", s["session_id"]):
            if r["run_id"] == result.run_id:
                events = observe.read_events("default", s["session_id"], r["run_id"])
                rs = next(e for e in events if e["kind"] == "run_start")
                meta = rs["meta"]
                assert meta["prompt_id"] == "p-1"
                assert meta["prompt_version_id"] == "pv-1"
                assert meta["agent_id"] == "a-1"
                assert meta["parent_run_id"] == "parent-1"
                assert meta["sweep_id"] == "sw-1"
                return
    raise AssertionError("run not found")


async def test_runner_propagates_thinking_to_model_response_event():
    import observe

    script = [
        ProviderResponse(
            text="t",
            thinking="step 1: scramble",
            tool_calls=[{"name": "scramble", "args": {"length": 4, "seed": 1}, "id": "toolu_t"}],
            stop_reason="tool_use",
            in_tokens=1,
            out_tokens=1,
        ),
        ProviderResponse(text="done", stop_reason="end_turn", in_tokens=1, out_tokens=1),
    ]
    runner = Runner(budget=Budget(cap_usd=1.0))
    cfg = RunConfig(provider=FakeProvider(script), max_turns=5)
    async with in_process_mcp_session() as session:
        result = await runner.run(cfg, session)

    for s in observe.list_sessions("default"):
        for r in observe.list_runs("default", s["session_id"]):
            if r["run_id"] == result.run_id:
                events = observe.read_events("default", s["session_id"], r["run_id"])
                mr = [e for e in events if e["kind"] == "model_response"]
                assert mr[0]["thinking"] == "step 1: scramble"
                assert mr[1]["thinking"] == ""
                return
    raise AssertionError("run not found")


async def test_runner_round_trips_text_chunks_to_model_response_event():
    """Streaming-replay regression: when the provider populates
    `ProviderResponse.text_chunks` (the ordered list of partial-text
    deltas captured while the response streamed in), the runner must
    log them on the `model_response` event so the EventInspector can
    surface a "streamed in N chunks" badge and (in the future) replay
    the response chunk-by-chunk.

    Pre-fix the runner had no `text_chunks` field at all on the
    event; downstream consumers had no way to tell streaming from
    one-shot.
    """
    import observe

    script = [
        ProviderResponse(
            text="hello world",
            text_chunks=["hello ", "world"],
            stop_reason="end_turn",
            in_tokens=2,
            out_tokens=2,
        ),
    ]
    runner = Runner(budget=Budget(cap_usd=1.0))
    cfg = RunConfig(provider=FakeProvider(script), max_turns=2)
    async with in_process_mcp_session() as session:
        result = await runner.run(cfg, session)

    for s in observe.list_sessions("default"):
        for r in observe.list_runs("default", s["session_id"]):
            if r["run_id"] == result.run_id:
                events = observe.read_events("default", s["session_id"], r["run_id"])
                mr = [e for e in events if e["kind"] == "model_response"]
                assert mr, "expected a model_response event"
                assert mr[0]["text"] == "hello world"
                # The chunks must round-trip in order, concatenating to
                # the final text. An empty list would indicate the
                # field was dropped on the wire.
                assert mr[0]["text_chunks"] == ["hello ", "world"]
                assert "".join(mr[0]["text_chunks"]) == mr[0]["text"]
                return
    raise AssertionError("run not found")


async def test_runner_emits_model_response_events():
    """Multi-turn fake provider should produce model_response events."""
    import observe

    runner = Runner(budget=Budget(cap_usd=1.0))
    cfg = RunConfig(provider=scenario_use_hint(scramble_seed=42, scramble_length=8))
    async with in_process_mcp_session() as session:
        result = await runner.run(cfg, session)

    assert result.run_id is not None
    sessions = observe.list_sessions("default")
    assert sessions, "expected at least one session"
    for s in sessions:
        runs = observe.list_runs("default", s["session_id"])
        for r in runs:
            if r["run_id"] == result.run_id:
                events = observe.read_events("default", s["session_id"], r["run_id"])
                mr = [e for e in events if e["kind"] == "model_response"]
                assert mr, "expected at least one model_response event"
                turns = [e["turn"] for e in mr]
                assert turns == sorted(turns)
                assert all(e.get("latency_ms") is not None for e in mr)
                return
    raise AssertionError(f"run_id {result.run_id} not found on disk")
