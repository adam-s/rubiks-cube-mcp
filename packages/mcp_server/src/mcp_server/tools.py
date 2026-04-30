"""FastMCP server: pure cube tools.

Tools are stateless transformers. The driving harness owns identity and
persistence. Optional observe side-channel: if `RUBIKS_WORKSPACE` /
`RUBIKS_SESSION_ID` / `RUBIKS_RUN_ID` are set, every tool call is appended
to that run's JSONL via `observe.Run.from_env()`. Used by the Claude Code
subprocess path. Unset = no side effects.
"""

from __future__ import annotations

import time
from typing import Any

from cube import CubeState, is_solved
from cube import apply_moves as _apply
from cube import scramble as _scramble
from cube import solve as _solve
from mcp.server.fastmcp import FastMCP
from observe import Run

mcp = FastMCP("rubiks-cube-mcp")


def _ms_since(t0_ns: int) -> int:
    return (time.perf_counter_ns() - t0_ns) // 1_000_000


def _maybe_log(
    tool: str, args: dict[str, Any], result_state: str, latency_ms: int, ok: bool, **extra: Any
) -> None:
    run = Run.from_env()
    if run is None:
        return
    try:
        run.log(
            "tool_call",
            tool=tool,
            args=args,
            result_state=result_state,
            latency_ms=latency_ms,
            ok=ok,
            **extra,
        )
    except Exception:
        pass


@mcp.tool()
def apply_moves(facelet: str, moves: str) -> dict[str, Any]:
    """Apply a whitespace-separated Singmaster move sequence to a facelet."""
    t0 = time.perf_counter_ns()
    try:
        new_facelet = _apply(CubeState(facelet=facelet), moves).facelet
        ok, err = True, None
    except Exception as e:
        new_facelet, ok, err = facelet, False, f"{type(e).__name__}: {e}"
    extra = {"error": err} if err else {}
    _maybe_log(
        "apply_moves", {"facelet": facelet, "moves": moves}, new_facelet, _ms_since(t0), ok, **extra
    )
    out: dict[str, Any] = {
        "facelet": new_facelet,
        "is_solved": is_solved(CubeState(facelet=new_facelet)),
    }
    if ok:
        out["moves_applied"] = moves
    else:
        out["error"] = err
    return out


@mcp.tool()
def scramble(length: int = 25, seed: int | None = None) -> dict[str, Any]:
    """Generate a random scramble. Returns the scrambled facelet and the moves."""
    t0 = time.perf_counter_ns()
    state, seq = _scramble(seed=seed, length=length)
    _maybe_log(
        "scramble",
        {"length": length, "seed": seed},
        state.facelet,
        _ms_since(t0),
        True,
        result={"scramble_moves": seq},
    )
    return {"facelet": state.facelet, "scramble_moves": seq}


@mcp.tool()
def solve_hint(facelet: str) -> dict[str, Any]:
    """Compute a Kociemba solve sequence for the given facelet."""
    t0 = time.perf_counter_ns()
    try:
        seq = _solve(CubeState(facelet=facelet))
        ok, err = True, None
    except Exception as e:
        seq, ok, err = "", False, f"{type(e).__name__}: {e}"
    extra = {"error": err} if err else {"result": {"hint": seq}}
    _maybe_log("solve_hint", {"facelet": facelet}, facelet, _ms_since(t0), ok, **extra)
    if ok:
        return {"hint": seq, "facelet": facelet}
    return {"error": err, "facelet": facelet}
