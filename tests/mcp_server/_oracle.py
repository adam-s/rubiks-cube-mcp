"""Reference-cube adapter (pycuber) for differential testing.

Reference library: **pycuber 0.2.2**.

Rationale: A 30-line probe of both candidate libraries showed pycuber gives a
trivially correct conversion to the Kociemba URFDLB facelet string — its
``cube.get_face('U')[r][c].colour`` is row-major in the same orientation
Kociemba expects, and the per-face center colour is, by definition, the face
letter for every sticker on that face. Mapping ``center.colour -> face_letter``
makes the conversion orientation-agnostic (pycuber's default colour scheme
puts yellow on top, but URFDLB is a topology, not a colour scheme — so the
adapter just trusts the centers). The probe produced byte-identical output to
the docs' canonical S1 = ``R U R' U'`` example. Pycuber is also pure Python
(no numpy), so it has fewer ways to drift. magiccube would also have worked
but pulls numpy and uses a less obvious facelet ordering.
"""

from __future__ import annotations

import pycuber as pc

FACE_ORDER = "URFDLB"
SOLVED_FACELET = "U" * 9 + "R" * 9 + "F" * 9 + "D" * 9 + "L" * 9 + "B" * 9


def new_solved():
    """Return a fresh solved pycuber Cube."""
    return pc.Cube()


def to_kociemba(cube) -> str:
    """Convert a pycuber Cube to a 54-char URFDLB Kociemba facelet string.

    Uses each face's center as the canonical face label, so it works regardless
    of the absolute colour scheme.
    """
    color_to_face = {cube.get_face(f)[1][1].colour: f for f in FACE_ORDER}
    out: list[str] = []
    for f in FACE_ORDER:
        face = cube.get_face(f)
        for r in range(3):
            for c in range(3):
                out.append(color_to_face[face[r][c].colour])
    return "".join(out)


def apply_to_oracle(cube, moves: str) -> None:
    """Apply a Singmaster move sequence in-place to a pycuber Cube."""
    moves = (moves or "").strip()
    if not moves:
        return
    cube(moves)


def from_kociemba(facelet: str):
    """Build a pycuber Cube whose Kociemba facelet equals `facelet`.

    Implementation: solve the input with kociemba (which is already a project
    dep), then apply that solution **in reverse-and-inverted** form to a fresh
    solved cube. That gives a cube in exactly the requested state. This is
    only used as a sanity check for bijectivity and for setup scenarios; it
    does not appear on the hot path of any differential test.
    """
    import kociemba

    sol = kociemba.solve(facelet)  # moves that solve `facelet`
    # Inverse-of-solution applied to SOLVED reproduces `facelet`.
    inv = invert_sequence(sol)
    cube = pc.Cube()
    if inv.strip():
        cube(inv)
    return cube


_INV = {"": "'", "'": "", "2": "2"}


def invert_token(tok: str) -> str:
    if not tok:
        return tok
    face, suffix = tok[0], tok[1:]
    return face + _INV[suffix]


def invert_sequence(moves: str) -> str:
    toks = (moves or "").split()
    return " ".join(invert_token(t) for t in reversed(toks))


def diff_positions(a: str, b: str) -> list[tuple[int, str, str]]:
    """Return list of (idx, a_char, b_char) where the strings differ."""
    return [(i, a[i], b[i]) for i in range(min(len(a), len(b))) if a[i] != b[i]]


def assert_facelets_equal(
    actual: str,
    expected: str,
    *,
    history: list[dict] | None = None,
    extra: str = "",
) -> None:
    """Custom assertion with rich failure context for differential checks."""
    if actual == expected:
        return
    diffs = diff_positions(actual, expected)
    msg_parts = ["Facelet divergence between MCP and reference."]
    if extra:
        msg_parts.append(extra)
    if history is not None:
        msg_parts.append(f"Tool call history ({len(history)} calls):")
        for i, h in enumerate(history):
            msg_parts.append(f"  [{i}] {h}")
    msg_parts.append(f"  MCP : {actual}")
    msg_parts.append(f"  REF : {expected}")
    msg_parts.append(f"  Diff at {len(diffs)} sticker positions: {diffs}")
    raise AssertionError("\n".join(msg_parts))
