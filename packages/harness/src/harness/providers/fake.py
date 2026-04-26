"""Scripted provider. NEVER hits an API.

Each scenario builds a list of ProviderResponse turns at construction time
using the real cube engine, so the canned tool calls actually solve (or fail
to solve) the cube when executed by the runner.
"""

from __future__ import annotations

import itertools
import random
from typing import Any

from cube import ALL_MOVES, scramble

from harness.providers import ProviderResponse

_INVERT = {
    **{m: m + "'" for m in "URFDLB"},
    **{m + "'": m for m in "URFDLB"},
    **{m + "2": m + "2" for m in "URFDLB"},
}


def _invert_sequence(seq: str) -> str:
    toks = seq.split()
    return " ".join(_INVERT[t] for t in reversed(toks))


_id_counter = itertools.count(1)


def _tid() -> str:
    return f"toolu_{next(_id_counter):04d}"


class FakeExhausted(RuntimeError):
    """Raised when a FakeProvider script is consumed.

    Was `StopIteration` historically; using that inside an async coroutine
    is converted to `RuntimeError` by PEP 479, so we use a dedicated class.
    """


class FakeProvider:
    """Pops one scripted response per query() call."""

    name = "fake"

    def __init__(self, script: list[ProviderResponse]):
        self._script = list(script)

    async def query(
        self,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> ProviderResponse:
        if not self._script:
            raise FakeExhausted("fake provider exhausted")
        return self._script.pop(0)


def _call(name: str, args: dict[str, Any], text: str | None = None) -> ProviderResponse:
    return ProviderResponse(
        text=text,
        tool_calls=[{"name": name, "args": args, "id": _tid()}],
        stop_reason="tool_use",
        in_tokens=50,
        out_tokens=20,
    )


def scenario_perfect_solve(scramble_seed: int = 42, scramble_length: int = 10) -> FakeProvider:
    """Agent scrambles, then applies the exact inverse — solves cleanly."""
    _, seq = scramble(seed=scramble_seed, length=scramble_length)
    inverse = _invert_sequence(seq)
    script = [
        _call("scramble", {"length": scramble_length, "seed": scramble_seed}),
        _call("apply_moves", {"moves": inverse}),
        ProviderResponse(text="Solved.", stop_reason="end_turn", in_tokens=10, out_tokens=5),
    ]
    return FakeProvider(script)


def scenario_use_hint(scramble_seed: int = 42, scramble_length: int = 10) -> FakeProvider:
    """Agent calls solve_hint, then applies it — solves but 'cheats'."""
    from cube import SOLVED
    from cube import apply_moves as _apply
    from cube import solve as _solve

    state, _seq = scramble(seed=scramble_seed, length=scramble_length)
    assert state.facelet != SOLVED.facelet
    hint = _solve(state)
    assert _apply(state, hint).facelet == SOLVED.facelet
    script = [
        _call("scramble", {"length": scramble_length, "seed": scramble_seed}),
        _call("solve_hint", {}),
        _call("apply_moves", {"moves": hint}),
        ProviderResponse(text="Used hint.", stop_reason="end_turn", in_tokens=10, out_tokens=5),
    ]
    return FakeProvider(script)


def scenario_flail_then_quit(turns: int = 5, seed: int = 0) -> FakeProvider:
    """Scramble, apply random single moves N times, then give up."""
    rng = random.Random(seed)
    script: list[ProviderResponse] = [
        _call("scramble", {"length": 10, "seed": seed}),
    ]
    for _ in range(turns):
        m = rng.choice(ALL_MOVES)
        script.append(_call("apply_moves", {"moves": m}))
    script.append(
        ProviderResponse(text="Giving up.", stop_reason="end_turn", in_tokens=10, out_tokens=5)
    )
    return FakeProvider(script)


__all__ = [
    "FakeExhausted",
    "FakeProvider",
    "scenario_flail_then_quit",
    "scenario_perfect_solve",
    "scenario_use_hint",
]
