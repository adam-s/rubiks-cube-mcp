"""CoachPromptView + TargetPromptView regression tests.

These pin the role-derivation contract — what makes a prompt "coach"
vs "target" — and the divergent stats columns each view attaches.
The point of the split is that each view shows ONLY its kind, with
ONLY the stats relevant to that kind, so the regressions guard those
two boundaries.

The shared `PromptStore` / `PromptService` machinery is tested
elsewhere; these tests focus on what the new view layer adds.
"""

from __future__ import annotations

from typing import Any

import pytest

from dashboard.services.coach_prompts import CoachPromptView
from dashboard.services.orchestrator import DEFAULT_COACH_PROMPT_BODY
from dashboard.services.target_prompts import TargetPromptView


# ── Helpers ─────────────────────────────────────────────────────────


def _seed_workspace(workspace: str) -> None:
    from observe.workspaces import Workspace, WorkspaceStore

    WorkspaceStore().put(Workspace(id=workspace, name=workspace, description=""))


def _seed_prompt(workspace: str, *, name: str, body: str = "v1") -> str:
    from dashboard.services.prompts import PromptService

    p = PromptService().save(workspace, prompt_id=None, name=name, body=body)
    return p.id


def _seed_agent(
    workspace: str, *, kind: str, prompt_id: str | None, name: str = "agent"
) -> str:
    from observe.agents import Agent, AgentStore

    saved = AgentStore().put(
        Agent(
            id="",
            name=name,
            provider="openai" if kind == "orchestrator" else "fake",
            model="gpt-4o-mini" if kind == "orchestrator" else None,
            kind=kind,
            prompt_id=prompt_id,
        ),
        workspace=workspace,
    )
    return saved.id


def _seed_loop_targeting(workspace: str, *, prompt_id: str) -> str:
    """Plant a loop record targeting `prompt_id`. Used to make a prompt
    a "target" via the loop-target signal (rather than via solver-agent
    linkage)."""
    from observe.evolution import EvolutionStore

    loop = EvolutionStore().create(
        workspace=workspace,
        target_prompt_id=prompt_id,
        orchestrator_agent_id="o",
        solver_agent_id="s",
        iteration_budget=1,
        cost_budget_usd=0.01,
    )
    return loop.id


def _seed_run(
    workspace: str,
    *,
    prompt_id: str,
    status: str = "solved",
    cost_usd: float = 0.0001,
) -> str:
    """Plant one minimal completed run targeting `prompt_id`. Goes
    through the live `observe.start_run` + `Run.end` API so it lands
    in the run index the same way a real run would.

    Note: `run.end()` only writes JSONL — the materialized run index
    is refreshed by `run_index.rebuild()` (or by the dashboard's API
    routes which call into the realtime publisher). Callers that
    want their seeded runs to show up in `run_index.recent()` must
    `observe.run_index.rebuild(workspace)` after seeding.
    """
    import observe

    run = observe.start_run(
        workspace=workspace,
        meta={"prompt_id": prompt_id},
    )
    # The reader accumulates cost from `provider_summary.total_cost_usd`
    # OR from `model_response.cost_delta_usd` events. A `cost_usd` placed
    # directly in run_start.meta is ignored (the reader overrides
    # meta["cost_usd"] with the accumulated value at the end). Emit a
    # provider_summary event so the seeded cost actually shows up.
    if cost_usd > 0:
        run.log("provider_summary", total_cost_usd=cost_usd, num_turns=1)
    run.end(status=status)
    return run.run_id


# ── target view: filters to target-only ─────────────────────────────


def test_target_view_excludes_coach_prompts() -> None:
    """A prompt linked ONLY by an orchestrator agent must NOT appear
    in the target view."""
    ws = "wsT_excl_coach"
    _seed_workspace(ws)
    coach_pid = _seed_prompt(ws, name="coachy")
    target_pid = _seed_prompt(ws, name="targety")

    _seed_agent(ws, kind="orchestrator", prompt_id=coach_pid)
    _seed_agent(ws, kind="solver", prompt_id=target_pid)

    target_rows = TargetPromptView().list(ws)
    ids = {r["id"] for r in target_rows}
    assert target_pid in ids, "solver-linked prompt should be a target"
    assert coach_pid not in ids, (
        "orchestrator-linked-only prompt leaked into target view"
    )


def test_coach_view_excludes_target_prompts() -> None:
    """A prompt linked ONLY by a solver agent (or as a loop target)
    must NOT appear in the coach view."""
    ws = "wsT_excl_target"
    _seed_workspace(ws)
    coach_pid = _seed_prompt(ws, name="coachy")
    target_pid = _seed_prompt(ws, name="targety")

    _seed_agent(ws, kind="orchestrator", prompt_id=coach_pid)
    _seed_agent(ws, kind="solver", prompt_id=target_pid)

    coach_rows = CoachPromptView().list(ws)
    ids = {r["id"] for r in coach_rows}
    assert coach_pid in ids
    assert target_pid not in ids, (
        "solver-linked-only prompt leaked into coach view"
    )


def test_dual_role_prompt_appears_in_both_views() -> None:
    """A single prompt linked from both an orchestrator agent AND a
    solver agent is rare but legal — the data model supports it. Both
    views must surface the same prompt."""
    ws = "wsT_dual"
    _seed_workspace(ws)
    pid = _seed_prompt(ws, name="dual")

    _seed_agent(ws, kind="orchestrator", prompt_id=pid, name="orch1")
    _seed_agent(ws, kind="solver", prompt_id=pid, name="solver1")

    target_rows = TargetPromptView().list(ws)
    coach_rows = CoachPromptView().list(ws)
    assert pid in {r["id"] for r in target_rows}
    assert pid in {r["id"] for r in coach_rows}


def test_loop_target_signal_makes_prompt_a_target() -> None:
    """A prompt with NO solver-agent linkage but referenced as
    `target_prompt_id` by a loop must show up as target."""
    ws = "wsT_loop"
    _seed_workspace(ws)
    pid = _seed_prompt(ws, name="loop-targeted")
    _seed_loop_targeting(ws, prompt_id=pid)

    target_rows = TargetPromptView().list(ws)
    assert pid in {r["id"] for r in target_rows}


# ── target view: run-stat aggregates ────────────────────────────────


def test_target_view_attaches_run_stats() -> None:
    """Each target row must carry n_runs, n_solved, total_cost_usd
    aggregated from the workspace's recent runs against that prompt."""
    ws = "wsT_stats"
    _seed_workspace(ws)
    pid = _seed_prompt(ws, name="evolved")
    _seed_agent(ws, kind="solver", prompt_id=pid)

    # Three runs against this prompt: 2 solved, 1 abandoned. Costs
    # roll up to 0.05.
    _seed_run(ws, prompt_id=pid, status="solved", cost_usd=0.02)
    _seed_run(ws, prompt_id=pid, status="solved", cost_usd=0.02)
    _seed_run(ws, prompt_id=pid, status="abandoned", cost_usd=0.01)
    # Force the materialized index to scan the JSONL files we just wrote.
    # In production the dashboard's realtime publisher updates the index
    # on each run-end event; tests skip that machinery and rebuild
    # directly.
    from observe import run_index

    run_index.rebuild(ws)

    target_rows = TargetPromptView().list(ws)
    by_id = {r["id"]: r for r in target_rows}
    assert pid in by_id
    row = by_id[pid]
    assert row["n_runs"] == 3, f"expected 3 runs, got {row['n_runs']}"
    assert row["n_solved"] == 2, f"expected 2 solved, got {row['n_solved']}"
    assert abs(row["total_cost_usd"] - 0.05) < 1e-9, (
        f"expected $0.05 total, got ${row['total_cost_usd']}"
    )
    assert row["kind"] == "target"


# ── coach view: linked-agent counts ─────────────────────────────────


def test_coach_view_attaches_linked_agent_count() -> None:
    """A coach prompt linked from N orchestrator agents must report
    `linked_agent_count == N`. This is the 1-to-many the user named
    explicitly in the plan."""
    ws = "wsT_coachN"
    _seed_workspace(ws)
    pid = _seed_prompt(ws, name="popular-coach", body=DEFAULT_COACH_PROMPT_BODY)

    # Three orchestrator agents all link to the same coach prompt.
    _seed_agent(ws, kind="orchestrator", prompt_id=pid, name="orchA")
    _seed_agent(ws, kind="orchestrator", prompt_id=pid, name="orchB")
    _seed_agent(ws, kind="orchestrator", prompt_id=pid, name="orchC")

    # Plus a solver agent linking to a DIFFERENT prompt — must not
    # contaminate the count.
    other = _seed_prompt(ws, name="solver-prompt")
    _seed_agent(ws, kind="solver", prompt_id=other, name="solver1")

    coach_rows = CoachPromptView().list(ws)
    by_id = {r["id"]: r for r in coach_rows}
    assert pid in by_id
    row = by_id[pid]
    assert row["linked_agent_count"] == 3, (
        f"expected 3 orchestrator links, got {row['linked_agent_count']}"
    )
    assert row["kind"] == "coach"


def test_coach_view_default_body_matches_orchestrator_fallback() -> None:
    """The default body the coach view seeds new prompts with MUST
    match the orchestrator service's fallback constant — otherwise the
    "+ new coach prompt" template would diverge from the actual
    behavior the user gets if they don't customize."""
    assert CoachPromptView.default_body() == DEFAULT_COACH_PROMPT_BODY


def test_coach_view_mint_seeds_default_body_when_unspecified() -> None:
    """Calling `mint` with no `body` produces a prompt whose head body
    equals `default_body()` — that's the path the UI's "+ new coach
    prompt" button takes."""
    ws = "wsT_mint_default"
    _seed_workspace(ws)
    minted = CoachPromptView().mint(ws, name="my-coach")
    head_id = minted["head_version_id"]
    head_version: dict[str, Any] = next(
        v for v in minted["versions"] if v["id"] == head_id
    )
    assert head_version["body"] == DEFAULT_COACH_PROMPT_BODY


def test_target_view_mint_seeds_empty_body_when_unspecified() -> None:
    """Target prompts have no useful starter template — mint with no
    `body` produces an empty body, leaving the user to fill it in."""
    ws = "wsT_target_mint"
    _seed_workspace(ws)
    minted = TargetPromptView().mint(ws, name="my-target")
    head_id = minted["head_version_id"]
    head_version: dict[str, Any] = next(
        v for v in minted["versions"] if v["id"] == head_id
    )
    assert head_version["body"] == ""


# Both mint helpers reject empty names — keep callers honest.


@pytest.mark.parametrize("view_factory", [CoachPromptView, TargetPromptView])
def test_mint_rejects_blank_name(view_factory) -> None:
    ws = "wsT_blank"
    _seed_workspace(ws)
    with pytest.raises(ValueError):
        view_factory().mint(ws, name="   ")
