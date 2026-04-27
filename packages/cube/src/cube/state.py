"""CubeState: Kociemba URFDLB facelet string. See docs/reference/cube-representations.md."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

FACE_LETTERS = frozenset("URFDLB")
FACE_ORDER = "URFDLB"  # Kociemba order: U(0-8) R(9-17) F(18-26) D(27-35) L(36-44) B(45-53)


class CubeState(BaseModel):
    """Kociemba URFDLB facelet string. 54 chars, face-letter charset."""

    facelet: str = Field(..., description="54-char URFDLB facelet string.")

    @field_validator("facelet")
    @classmethod
    def _validate(cls, v: str) -> str:
        if len(v) != 54:
            raise ValueError(f"facelet must be 54 chars, got {len(v)}")
        bad = set(v) - FACE_LETTERS
        if bad:
            raise ValueError(f"facelet contains invalid letters: {sorted(bad)}")
        return v


SOLVED = CubeState(facelet="U" * 9 + "R" * 9 + "F" * 9 + "D" * 9 + "L" * 9 + "B" * 9)


def is_solved(state: CubeState) -> bool:
    return state.facelet == SOLVED.facelet
