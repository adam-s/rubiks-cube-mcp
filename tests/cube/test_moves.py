from cube import SOLVED, apply_moves, is_solved


def test_move_then_inverse_is_identity():
    for m in ["U", "D", "R", "L", "F", "B"]:
        s = apply_moves(SOLVED, f"{m} {m}'")
        assert is_solved(s)


def test_quadruple_face_turn_is_identity():
    for m in ["U", "D", "R", "L", "F", "B"]:
        s = apply_moves(SOLVED, " ".join([m] * 4))
        assert is_solved(s)


def test_sexy_move_six_times_is_identity():
    s = apply_moves(SOLVED, " ".join(["R U R' U'"] * 6))
    assert is_solved(s)
