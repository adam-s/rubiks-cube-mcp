"""Random scramble generator."""

from __future__ import annotations

import random

from cube.moves import ALL_MOVES, apply_moves
from cube.state import SOLVED, CubeState

_MAX_SCRAMBLE_LENGTH = 1000


def scramble(seed: int | None = None, length: int = 25) -> tuple[CubeState, str]:
    """Generate a random scramble. Avoids consecutive moves on the same face."""
    if not 1 <= length <= _MAX_SCRAMBLE_LENGTH:
        raise ValueError(f"scramble length must be in [1, {_MAX_SCRAMBLE_LENGTH}], got {length}")
    rng = random.Random(seed)
    moves: list[str] = []
    last_face: str | None = None
    while len(moves) < length:
        m = rng.choice(ALL_MOVES)
        face = m[0]
        if face == last_face:
            continue
        moves.append(m)
        last_face = face
    seq = " ".join(moves)
    return apply_moves(SOLVED, seq), seq
