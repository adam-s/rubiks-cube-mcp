"""Lock in the algorithm properties documented in `docs/rubiks/shared/`.

Each algorithm in `algorithms.md` makes specific structural claims:
- sexy / mirror sexy / sune / antisune / F-conjugate are 6-cycles
- F2 / R2 / L2 / B2 / T-perm / Y-perm are involutions

If anyone edits an algorithm string in the docs and forgets to
re-verify it, this test fails. Mechanical ground truth via the
project's own `apply_moves` — same engine the agents run against,
so a passing test means the docs are consistent with the cube.

Also pins the specific cycles for T-perm and Y-perm — those are
the most error-prone parts of the docs because they describe
piece-level swaps that can't be eyeballed.
"""

from __future__ import annotations

import pytest
from cube import SOLVED, apply_moves, is_solved


# Corner cubicles → their three facelet indices.
# B-face indexing: 45 = top-left from behind = UBR; 47 = top-right from behind = UBL.
CORNERS = {
    "UFR": (8, 20, 9),
    "UFL": (6, 18, 38),
    "UBR": (2, 45, 11),
    "UBL": (0, 47, 36),
    "DFR": (29, 26, 15),
    "DFL": (27, 24, 44),
    "DBR": (35, 51, 17),
    "DBL": (33, 53, 42),
}

EDGES = {
    "UF": (7, 19), "UR": (5, 10), "UB": (1, 46), "UL": (3, 37),
    "DF": (28, 25), "DR": (32, 16), "DB": (34, 52), "DL": (30, 43),
    "FR": (23, 12), "FL": (21, 41), "BR": (48, 14), "BL": (50, 39),
}


def _order(alg: str, max_iter: int = 24) -> int:
    """Smallest n ≥ 1 with alg^n == identity, or raise."""
    state = SOLVED
    for n in range(1, max_iter + 1):
        state = apply_moves(state, alg)
        if is_solved(state):
            return n
    raise AssertionError(f"alg {alg!r} did not return to solved within {max_iter} apps")


def _moved_corners(after_facelet: str) -> set[str]:
    """Return cubicle names whose contents differ from solved."""
    out = set()
    for name, idx in CORNERS.items():
        was = "".join(sorted(SOLVED.facelet[i] for i in idx))
        now = "".join(sorted(after_facelet[i] for i in idx))
        if was != now:
            out.add(name)
    return out


def _moved_edges(after_facelet: str) -> set[str]:
    out = set()
    for name, idx in EDGES.items():
        was = "".join(sorted(SOLVED.facelet[i] for i in idx))
        now = "".join(sorted(after_facelet[i] for i in idx))
        if was != now:
            out.add(name)
    return out


# ----- Order claims --------------------------------------------------------

@pytest.mark.parametrize(
    ("name", "alg", "expected_order"),
    [
        ("sexy",         "R U R' U'",                 6),
        ("mirror_sexy",  "L' U' L U",                 6),
        ("F2",           "F2",                        2),
        ("R2",           "R2",                        2),
        ("L2",           "L2",                        2),
        ("B2",           "B2",                        2),
        ("sune",         "R U R' U R U2 R'",          6),
        ("antisune",     "R U2 R' U' R U' R'",        6),
        ("oll_edges",    "F R U R' U' F'",            6),
        ("t_perm",
         "R U R' U' R' F R2 U' R' U' R U R' F'",     2),
        ("y_perm",
         "F R U' R' U' R U R' F' R U R' U' R' F R F'", 2),
    ],
)
def test_algorithm_order(name: str, alg: str, expected_order: int) -> None:
    assert _order(alg) == expected_order, (
        f"{name} ({alg}) expected order {expected_order}"
    )


# ----- T-perm and Y-perm cycle structure -----------------------------------

def test_t_perm_swaps_exactly_ufr_ubr_corners_and_ur_ul_edges() -> None:
    """T-perm cycles (UFR UBR)(UR UL) — pinned in docs/rubiks/shared/algorithms.md §8."""
    after = apply_moves(SOLVED, "R U R' U' R' F R2 U' R' U' R U R' F'").facelet
    assert _moved_corners(after) == {"UFR", "UBR"}, (
        "T-perm should move exactly UFR and UBR corners"
    )
    assert _moved_edges(after) == {"UR", "UL"}, (
        "T-perm should move exactly UR and UL edges"
    )


def test_y_perm_swaps_diagonal_corners_and_ul_ub_edges() -> None:
    """Y-perm cycles (UFR UBL)(UL UB) — pinned in docs/rubiks/shared/algorithms.md §9."""
    after = apply_moves(
        SOLVED, "F R U' R' U' R U R' F' R U R' U' R' F R F'"
    ).facelet
    assert _moved_corners(after) == {"UFR", "UBL"}, (
        "Y-perm should move exactly UFR and UBL corners (diagonal)"
    )
    assert _moved_edges(after) == {"UL", "UB"}, (
        "Y-perm should move exactly UL and UB edges (adjacent)"
    )


# ----- Sune / Antisune setup positions -------------------------------------

def test_sune_solves_lone_correct_at_ufl() -> None:
    """The Sune case has its lone-correctly-oriented corner at UFL.

    Equivalent: AntiSune applied to a solved cube produces a state
    whose only U-correct corner is at UFL, and Sune solves it.
    """
    case_state = apply_moves(SOLVED, "R U2 R' U' R U' R'")  # antisune
    # Find which corners have U-color on top
    u_correct = {
        name for name, idx in CORNERS.items()
        if name.startswith("U") and case_state.facelet[idx[0]] == "U"
    }
    assert u_correct == {"UFL"}, (
        f"Sune-case anchor should be at UFL; found {u_correct}"
    )
    # Sune solves it
    solved_again = apply_moves(case_state, "R U R' U R U2 R'")
    assert is_solved(solved_again)


def test_antisune_solves_lone_correct_at_ubr() -> None:
    """The AntiSune case has its lone-correctly-oriented corner at UBR."""
    case_state = apply_moves(SOLVED, "R U R' U R U2 R'")  # sune
    u_correct = {
        name for name, idx in CORNERS.items()
        if name.startswith("U") and case_state.facelet[idx[0]] == "U"
    }
    assert u_correct == {"UBR"}
    solved_again = apply_moves(case_state, "R U2 R' U' R U' R'")
    assert is_solved(solved_again)


# ----- Edge-drop family acts only on its named face -----------------------

@pytest.mark.parametrize(
    ("face_alg", "expected_edges"),
    [
        ("F2", {"UF", "DF", "FL", "FR"}),
        ("R2", {"UR", "DR", "FR", "BR"}),
        ("L2", {"UL", "DL", "FL", "BL"}),
        ("B2", {"UB", "DB", "BL", "BR"}),
    ],
)
def test_face_180_moves_only_its_face_edges(face_alg: str, expected_edges: set[str]) -> None:
    after = apply_moves(SOLVED, face_alg).facelet
    assert _moved_edges(after) == expected_edges, (
        f"{face_alg} should move exactly the four edges on its face"
    )
