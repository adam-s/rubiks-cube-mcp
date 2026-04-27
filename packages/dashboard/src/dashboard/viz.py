"""SVG render of a cube state as the unfolded cross net.

Pure function. The Svelte CubeNet component mirrors this layout — keep the
two in lock-step. Colors and layout match docs/reference/cube-representations.md.
"""

from __future__ import annotations

from cube import CubeState

# Speedcubing scheme (face letter -> hex).
FACE_COLORS: dict[str, str] = {
    "U": "#FFFFFF",
    "R": "#C41E3A",
    "F": "#009E60",
    "D": "#FFED00",
    "L": "#FF5800",
    "B": "#0051BA",
}

FACE_POS: dict[str, tuple[int, int]] = {
    "U": (3, 0),
    "L": (0, 3),
    "F": (3, 3),
    "R": (6, 3),
    "B": (9, 3),
    "D": (3, 6),
}

CELL = 28
STROKE = "#222"


def _face_offset(face: str) -> int:
    return "URFDLB".index(face) * 9


def render_cube(state: CubeState) -> str:
    s = state.facelet
    width = 12 * CELL
    height = 9 * CELL
    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}">',
        '<rect width="100%" height="100%" fill="#f5f5f5"/>',
    ]
    for face, (fc, fr) in FACE_POS.items():
        base = _face_offset(face)
        for i in range(9):
            r, c = divmod(i, 3)
            x = (fc + c) * CELL
            y = (fr + r) * CELL
            letter = s[base + i]
            color = FACE_COLORS[letter]
            parts.append(
                f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" '
                f'fill="{color}" stroke="{STROKE}" stroke-width="1"/>'
            )
    parts.append("</svg>")
    return "".join(parts)
