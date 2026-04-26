"""Kociemba solver wrapper.

`kociemba` ships a C extension wheel for speed, but the wheel architecture
doesn't match every machine (notably arm64 macOS without a matching wheel).
On those, kociemba falls back to a pure-Python implementation of the same
algorithm and emits a `SlowContextWarning` at import time. The fallback is
correct (proved by our differential test suite) and fast enough for our use
case (~1s per solve). We suppress the warning so cloners on any architecture
get the same clean console output. If you want native speed and have an
architecture-matched wheel, the C extension still loads automatically — no
warning fires in that case anyway.
"""

from __future__ import annotations

import warnings

from cube.state import CubeState, is_solved

# Silence the SlowContextWarning at first kociemba import. Scoped to that
# module so we don't accidentally swallow unrelated warnings.
with warnings.catch_warnings():
    warnings.filterwarnings("ignore", module="kociemba")
    try:
        import kociemba as _kociemba  # type: ignore[import-not-found]
    except Exception:  # pragma: no cover
        _kociemba = None


def solve(state: CubeState) -> str:
    """Return a Singmaster solve sequence. Empty string if already solved."""
    if is_solved(state):
        return ""
    if _kociemba is None:
        raise NotImplementedError(
            "kociemba solver unavailable; install `kociemba` to enable solve()"
        )
    return _kociemba.solve(state.facelet)
