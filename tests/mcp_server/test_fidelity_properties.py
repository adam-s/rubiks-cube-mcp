"""Pure cube-engine fidelity properties — no MCP layer.

Isolates "is the engine correct" from "is the MCP wiring correct."
"""

from __future__ import annotations

import kociemba
import pytest
from cube import SOLVED, apply_moves, is_solved
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from tests.mcp_server._oracle import (
    apply_to_oracle,
    invert_sequence,
    new_solved,
    to_kociemba,
)

pytestmark = [pytest.mark.fidelity]

BASE_MOVES = [f + s for f in "URFDLB" for s in ("", "'", "2")]


@settings(
    max_examples=1000,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
@given(seq=st.lists(st.sampled_from(BASE_MOVES), min_size=0, max_size=30))
def test_engine_matches_reference(seq):
    moves = " ".join(seq)
    state = apply_moves(SOLVED, moves)
    ref = new_solved()
    apply_to_oracle(ref, moves)
    assert state.facelet == to_kociemba(ref), (
        f"engine vs reference disagree on {moves!r}\n"
        f"  engine: {state.facelet}\n  ref   : {to_kociemba(ref)}"
    )


@pytest.mark.parametrize("face", list("URFDLB"))
def test_quarter_turn_has_order_4(face: str):
    s = SOLVED
    for _ in range(4):
        s = apply_moves(s, face)
    assert s.facelet == SOLVED.facelet, f"{face}^4 must be identity"


@pytest.mark.parametrize("face", list("URFDLB"))
def test_half_turn_has_order_2(face: str):
    s = SOLVED
    s = apply_moves(s, f"{face}2")
    s = apply_moves(s, f"{face}2")
    assert s.facelet == SOLVED.facelet, f"({face}2)^2 must be identity"


@settings(
    max_examples=200,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
@given(
    a=st.sampled_from(BASE_MOVES),
    b=st.sampled_from(BASE_MOVES),
)
def test_composition_is_associative_with_concatenation(a, b):
    s_combined = apply_moves(SOLVED, f"{a} {b}")
    s_step = apply_moves(apply_moves(SOLVED, a), b)
    assert s_combined.facelet == s_step.facelet


@settings(
    max_examples=200,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
@given(seq=st.lists(st.sampled_from(BASE_MOVES), min_size=0, max_size=20))
def test_determinism(seq):
    moves = " ".join(seq)
    a = apply_moves(SOLVED, moves)
    b = apply_moves(SOLVED, moves)
    assert a.facelet == b.facelet


@settings(
    max_examples=100,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
@given(seq=st.lists(st.sampled_from(BASE_MOVES), min_size=0, max_size=20))
def test_inverse_property(seq):
    moves = " ".join(seq)
    inv = invert_sequence(moves)
    s = apply_moves(SOLVED, moves)
    s = apply_moves(s, inv)
    assert s.facelet == SOLVED.facelet
    assert is_solved(s)


@settings(
    max_examples=30,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
@given(seq=st.lists(st.sampled_from(BASE_MOVES), min_size=1, max_size=15))
def test_kociemba_reachability(seq):
    """Every state our engine produces from SOLVED must be solvable by kociemba."""
    moves = " ".join(seq)
    s = apply_moves(SOLVED, moves)
    sol = kociemba.solve(s.facelet)
    assert sol is not None
    # And applying the solution to the state should yield SOLVED.
    final = apply_moves(s, sol)
    assert final.facelet == SOLVED.facelet
