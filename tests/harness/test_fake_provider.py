import pytest
from cube import SOLVED
from cube import apply_moves as _apply
from cube import scramble as _scramble
from harness.providers.fake import (
    scenario_flail_then_quit,
    scenario_perfect_solve,
    scenario_use_hint,
)

pytestmark = pytest.mark.anyio


async def _replay(provider) -> list:
    from harness.providers.fake import FakeExhausted

    out = []
    while True:
        try:
            out.append(await provider.query("sys", [], []))
        except FakeExhausted:
            return out


async def test_perfect_solve_script_actually_solves():
    """Replay the canned tool calls against the cube — must end SOLVED."""
    seed, length = 42, 10
    provider = scenario_perfect_solve(scramble_seed=seed, scramble_length=length)
    responses = await _replay(provider)
    state, _ = _scramble(seed=seed, length=length)
    assert state.facelet != SOLVED.facelet
    apply_calls = [c for r in responses for c in r.tool_calls if c["name"] == "apply_moves"]
    assert apply_calls
    for c in apply_calls:
        state = _apply(state, c["args"]["moves"])
    assert state.facelet == SOLVED.facelet


async def test_use_hint_script_actually_solves():
    seed, length = 42, 10
    provider = scenario_use_hint(scramble_seed=seed, scramble_length=length)
    responses = await _replay(provider)
    state, _ = _scramble(seed=seed, length=length)
    tool_names = [c["name"] for r in responses for c in r.tool_calls]
    assert "solve_hint" in tool_names, "scenario_use_hint must emit a solve_hint call"
    apply_calls = [c for r in responses for c in r.tool_calls if c["name"] == "apply_moves"]
    assert apply_calls
    for c in apply_calls:
        state = _apply(state, c["args"]["moves"])
    assert state.facelet == SOLVED.facelet


async def test_flail_then_quit_ends_abandoned():
    provider = scenario_flail_then_quit(turns=3, seed=0)
    responses = await _replay(provider)
    apply_calls = [c for r in responses for c in r.tool_calls if c["name"] == "apply_moves"]
    assert len(apply_calls) == 3
    # Final response is end_turn with no tool calls.
    assert responses[-1].stop_reason == "end_turn"


async def test_exhausted_provider_raises():
    from harness.providers.fake import FakeExhausted, FakeProvider

    p = FakeProvider([])
    with pytest.raises(FakeExhausted):
        await p.query("", [], [])
