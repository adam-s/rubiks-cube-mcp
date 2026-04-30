"""Differential test harness: every MCP cube operation is mirrored against
pycuber as an independent oracle.

The cube tools are pure: we thread the facelet through each call ourselves.
"""

from __future__ import annotations

import json

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from mcp.shared.memory import create_connected_server_and_client_session

from tests.mcp_server._oracle import (
    SOLVED_FACELET,
    apply_to_oracle,
    assert_facelets_equal,
    invert_sequence,
    new_solved,
    to_kociemba,
)

pytestmark = [pytest.mark.differential, pytest.mark.anyio]

BASE_MOVES = [f + s for f in "URFDLB" for s in ("", "'", "2")]


@pytest.fixture(scope="module")
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="module")
async def mcp_session():
    """Module-scoped in-process MCP session.

    Hypothesis tests below run hundreds of examples; spawning a fresh
    in-process server+client per example is what previously forced
    `HealthCheck.too_slow` to be suppressed and what made shrinking biased
    toward short sequences. The cube tools are pure (no state survives
    across calls), so session reuse is safe.
    """
    from mcp_server.tools import mcp

    async with create_connected_server_and_client_session(mcp._mcp_server) as session:
        await session.initialize()
        yield session


def _result(r) -> dict:
    assert not r.isError, f"tool errored: {r}"
    return json.loads(r.content[0].text)


async def _apply(session, facelet: str, moves: str):
    return _result(await session.call_tool("apply_moves", {"facelet": facelet, "moves": moves}))


async def _scramble(session, *, length=25, seed=None):
    return _result(await session.call_tool("scramble", {"length": length, "seed": seed}))


async def _hint(session, facelet: str):
    return _result(await session.call_tool("solve_hint", {"facelet": facelet}))


# -----------------------------------------------------------------------------
# A. Identity sequences
# -----------------------------------------------------------------------------

IDENTITY_CASES = []
for face in "URFDLB":
    IDENTITY_CASES.extend(
        [
            (face, f"{face} {face} {face} {face}"),
            (face, f"{face}2 {face}2"),
            (face, f"{face} {face}'"),
            (face, f"{face}' {face}"),
            (face, f"{face}2 {face}2 {face}2 {face}2"),
        ]
    )


@pytest.mark.parametrize("face,seq", IDENTITY_CASES, ids=[f"{f}:{s}" for f, s in IDENTITY_CASES])
async def test_identity_sequences(face: str, seq: str):
    from mcp_server.tools import mcp

    ref = new_solved()
    history: list[dict] = []
    facelet = SOLVED_FACELET
    async with create_connected_server_and_client_session(mcp._mcp_server) as session:
        await session.initialize()
        for tok in seq.split():
            r = await _apply(session, facelet, tok)
            facelet = r["facelet"]
            apply_to_oracle(ref, tok)
            history.append({"apply_moves": tok})
            assert_facelets_equal(facelet, to_kociemba(ref), history=history)
        assert facelet == SOLVED_FACELET


# -----------------------------------------------------------------------------
# B. Known commutators / algorithms
# -----------------------------------------------------------------------------

ALG_CASES = [
    ("sexy_x6", "R U R' U'", 6),
    ("sune_x6", "R U R' U R U2 R'", 6),
    ("uperm_x3", "R U' R U R U R U' R' U' R2", 3),
    ("tperm_x2", "R U R' U' R' F R2 U' R' U' R U R' F'", 2),
]


@pytest.mark.parametrize("name,alg,reps", ALG_CASES, ids=[c[0] for c in ALG_CASES])
async def test_known_algorithms(name: str, alg: str, reps: int):
    from mcp_server.tools import mcp

    ref = new_solved()
    history: list[dict] = []
    facelet = SOLVED_FACELET
    async with create_connected_server_and_client_session(mcp._mcp_server) as session:
        await session.initialize()
        for i in range(reps):
            r = await _apply(session, facelet, alg)
            facelet = r["facelet"]
            apply_to_oracle(ref, alg)
            history.append({"apply_moves": alg, "rep": i})
            assert_facelets_equal(facelet, to_kociemba(ref), history=history)
        assert facelet == SOLVED_FACELET


# -----------------------------------------------------------------------------
# C. Random sequences via Hypothesis
# -----------------------------------------------------------------------------


@settings(
    max_examples=200,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(seq=st.lists(st.sampled_from(BASE_MOVES), min_size=1, max_size=30))
async def test_random_sequences_agree(seq: list[str], mcp_session):
    ref = new_solved()
    history: list[dict] = []
    facelet = SOLVED_FACELET
    for tok in seq:
        r = await _apply(mcp_session, facelet, tok)
        facelet = r["facelet"]
        apply_to_oracle(ref, tok)
        history.append({"apply_moves": tok})
        assert_facelets_equal(facelet, to_kociemba(ref), history=history)


# -----------------------------------------------------------------------------
# D. Scramble + solve roundtrip
# -----------------------------------------------------------------------------


@pytest.mark.parametrize("seed", list(range(50)))
async def test_scramble_then_solve_roundtrip(seed: int):
    from mcp_server.tools import mcp

    ref = new_solved()
    history: list[dict] = []
    async with create_connected_server_and_client_session(mcp._mcp_server) as session:
        await session.initialize()

        s = await _scramble(session, length=20, seed=seed)
        facelet = s["facelet"]
        apply_to_oracle(ref, s["scramble_moves"])
        history.append({"scramble": {"seed": seed, "length": 20, "moves": s["scramble_moves"]}})
        assert_facelets_equal(facelet, to_kociemba(ref), history=history)

        hint = await _hint(session, facelet)
        applied = await _apply(session, facelet, hint["hint"])
        apply_to_oracle(ref, hint["hint"])
        history.append({"solve_hint": hint["hint"]})
        history.append({"apply_moves": hint["hint"]})

        assert applied["is_solved"]
        assert_facelets_equal(applied["facelet"], to_kociemba(ref), history=history)
        assert applied["facelet"] == SOLVED_FACELET


# -----------------------------------------------------------------------------
# E. Inverse property: M then inv(M) == solved on both sides
# -----------------------------------------------------------------------------


@settings(
    max_examples=100,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(seq=st.lists(st.sampled_from(BASE_MOVES), min_size=0, max_size=20))
async def test_inverse_returns_to_solved(seq: list[str], mcp_session):
    moves = " ".join(seq)
    inv = invert_sequence(moves)
    ref = new_solved()
    history: list[dict] = []
    facelet = SOLVED_FACELET

    if moves.strip():
        r = await _apply(mcp_session, facelet, moves)
        facelet = r["facelet"]
        apply_to_oracle(ref, moves)
        history.append({"apply_moves": moves})
        assert_facelets_equal(facelet, to_kociemba(ref), history=history)

    if inv.strip():
        r = await _apply(mcp_session, facelet, inv)
        facelet = r["facelet"]
        apply_to_oracle(ref, inv)
        history.append({"apply_moves": inv})
        assert_facelets_equal(facelet, to_kociemba(ref), history=history)

    assert facelet == SOLVED_FACELET
    assert to_kociemba(ref) == SOLVED_FACELET
