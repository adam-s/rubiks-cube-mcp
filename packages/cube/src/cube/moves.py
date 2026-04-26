"""Move tables and application. Pure permutations on the 54-char facelet string."""

from __future__ import annotations

from cube.state import SOLVED, CubeState


def _cycles_to_perm(cycles: list[list[int]]) -> tuple[int, ...]:
    """Cycles describe forward motion: a sticker at cycle[i] moves to cycle[i+1].
    The returned permutation P satisfies new[dst] = old[P[dst]].
    """
    p = list(range(54))
    for cyc in cycles:
        n = len(cyc)
        for i in range(n):
            src = cyc[i]
            dst = cyc[(i + 1) % n]
            p[dst] = src
    return tuple(p)


_U_CYCLES = [
    [0, 2, 8, 6],
    [1, 5, 7, 3],
    [18, 36, 45, 9],
    [19, 37, 46, 10],
    [20, 38, 47, 11],
]

_D_CYCLES = [
    [27, 29, 35, 33],
    [28, 32, 34, 30],
    [24, 15, 51, 42],
    [25, 16, 52, 43],
    [26, 17, 53, 44],
]

_R_CYCLES = [
    [9, 11, 17, 15],
    [10, 14, 16, 12],
    [8, 45, 35, 26],
    [5, 48, 32, 23],
    [2, 51, 29, 20],
]

_L_CYCLES = [
    [36, 38, 44, 42],
    [37, 41, 43, 39],
    [0, 18, 27, 53],
    [3, 21, 30, 50],
    [6, 24, 33, 47],
]

_F_CYCLES = [
    [18, 20, 26, 24],
    [19, 23, 25, 21],
    [6, 9, 29, 44],
    [7, 12, 28, 41],
    [8, 15, 27, 38],
]

_B_CYCLES = [
    [45, 47, 53, 51],
    [46, 50, 52, 48],
    [2, 36, 33, 17],
    [1, 39, 34, 14],
    [0, 42, 35, 11],
]


_BASE_PERMS = {
    "U": _cycles_to_perm(_U_CYCLES),
    "D": _cycles_to_perm(_D_CYCLES),
    "R": _cycles_to_perm(_R_CYCLES),
    "L": _cycles_to_perm(_L_CYCLES),
    "F": _cycles_to_perm(_F_CYCLES),
    "B": _cycles_to_perm(_B_CYCLES),
}


def _invert(p: tuple[int, ...]) -> tuple[int, ...]:
    inv = [0] * 54
    for i, src in enumerate(p):
        inv[src] = i
    return tuple(inv)


def _compose(a: tuple[int, ...], b: tuple[int, ...]) -> tuple[int, ...]:
    return tuple(a[b[i]] for i in range(54))


_MOVE_PERMS: dict[str, tuple[int, ...]] = {}
for _face, _p in _BASE_PERMS.items():
    _MOVE_PERMS[_face] = _p
    _MOVE_PERMS[_face + "'"] = _invert(_p)
    _MOVE_PERMS[_face + "2"] = _compose(_p, _p)


ALL_MOVES = list(_MOVE_PERMS.keys())


def _apply_perm(facelet: str, perm: tuple[int, ...]) -> str:
    return "".join(facelet[perm[i]] for i in range(54))


def apply_move(state: CubeState, move: str) -> CubeState:
    if move not in _MOVE_PERMS:
        raise ValueError(f"unknown move: {move!r}")
    return CubeState(facelet=_apply_perm(state.facelet, _MOVE_PERMS[move]))


def apply_moves(state: CubeState, sequence: str) -> CubeState:
    s = state.facelet
    for tok in sequence.split():
        if tok not in _MOVE_PERMS:
            raise ValueError(f"unknown move: {tok!r}")
        s = _apply_perm(s, _MOVE_PERMS[tok])
    return CubeState(facelet=s)


__all__ = ["apply_move", "apply_moves", "ALL_MOVES", "SOLVED"]
