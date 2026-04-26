from cube import SOLVED, apply_moves, is_solved, scramble, solve


def test_solve_roundtrip():
    state, _seq = scramble(seed=7, length=20)
    sol = solve(state)
    final = apply_moves(state, sol)
    assert is_solved(final)


def test_solve_solved_returns_empty():
    assert solve(SOLVED) == ""
