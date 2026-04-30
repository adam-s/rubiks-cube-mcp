import pytest
from cube import SOLVED, apply_moves, scramble


def test_scramble_deterministic_with_seed():
    s1, seq1 = scramble(seed=123, length=20)
    s2, seq2 = scramble(seed=123, length=20)
    assert seq1 == seq2
    assert s1.facelet == s2.facelet


def test_scramble_length_one_returns_single_move():
    state, seq = scramble(seed=1, length=1)
    tokens = seq.split()
    assert len(tokens) == 1
    # Single Singmaster face token: U/R/F/D/L/B optionally + ' or 2.
    assert tokens[0][0] in "URFDLB"
    assert state.facelet != SOLVED.facelet


def test_scramble_length_zero_rejected():
    with pytest.raises(ValueError):
        scramble(seed=0, length=0)


def test_scramble_moves_reproduce_returned_facelet():
    """The two return values must agree: applying the moves to SOLVED
    must produce the returned facelet. A scramble that returned a
    facelet inconsistent with its move list would silently corrupt
    every downstream solve."""
    for seed in (0, 1, 7, 42, 999):
        state, seq = scramble(seed=seed, length=15)
        replayed = apply_moves(SOLVED, seq)
        assert replayed.facelet == state.facelet, f"mismatch at seed={seed}"
