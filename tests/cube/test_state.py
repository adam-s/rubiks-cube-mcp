from cube import SOLVED, is_solved


def test_solved_invariant():
    assert is_solved(SOLVED)
    assert len(SOLVED.facelet) == 54
