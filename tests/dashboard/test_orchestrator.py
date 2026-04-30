"""Safety-critical tests for OrchestratorService.

These tests are the gate before we ship any UI surface for the loop:
the cost ceiling and the emergency stop must be airtight, because
real money is on the line. Every test below corresponds to a guarantee
listed in the plan's "Cost control & emergency stop" section.

We use no real LLM and no real harness. The OrchestratorCallable is an
in-process fake that returns canned plans with controllable cost; the
launch + summarize functions are stubbed so each "sub-run" is just an
in-memory record. This lets us isolate the loop's state machine and
budget bookkeeping from the harness's complexity.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

import pytest

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


from dashboard.control import LaunchSpec, RunHandle, RunRegistry  # noqa: E402
from dashboard.realtime import Hub  # noqa: E402
from dashboard.services.orchestrator import (  # noqa: E402
    LoopAlreadyExists,
    OrchestratorCallable,
    OrchestratorPlan,
    OrchestratorService,
)
from dashboard.services.prompts import PromptService  # noqa: E402
from dashboard.services.realtime import RealtimeService  # noqa: E402
from observe.evolution import EvolutionLoop, EvolutionStore, Iteration  # noqa: E402

# ── Test doubles ────────────────────────────────────────────────────


@dataclass
class _SubRunRecord:
    workspace: str
    session_id: str
    run_id: str
    spec_loop_id: str | None
    spec_iteration_index: int | None
    cost_usd: float
    is_solved: bool
    status: str = "active"
    handle: RunHandle | None = None
    cancel_event: asyncio.Event = field(default_factory=asyncio.Event)


class _FakeHarness:
    """A stub for `dashboard.control.launch` + `observe.summarize_run`.

    Each launched "sub-run" is a real RunHandle wrapping an asyncio.Task
    that sleeps for `run_duration_s` then flips the run's summary status
    to terminal. Cancel propagates: `RunHandle.cancel()` cancels the
    underlying task. Summarize returns the canned cost / is_solved
    after termination.
    """

    def __init__(
        self,
        registry: RunRegistry,
        *,
        sub_run_cost: float = 0.0,
        sub_run_solved: bool = True,
        run_duration_s: float = 0.05,
    ) -> None:
        self.registry = registry
        self.sub_run_cost = sub_run_cost
        self.sub_run_solved = sub_run_solved
        self.run_duration_s = run_duration_s
        self.records: dict[str, _SubRunRecord] = {}
        self._counter = 0

    async def launch(
        self,
        spec: Any,
        *,
        registry: RunRegistry,
        publish: Callable[..., Awaitable[None]] | None = None,
    ) -> list[dict[str, Any]]:
        # Keep the fake honest. Without this assertion the orchestrator
        # could pass a duck-typed object missing fields LaunchSpec gains
        # over time, and the suite would never notice until the real
        # harness blew up at runtime.
        assert isinstance(spec, LaunchSpec), f"expected LaunchSpec, got {type(spec).__name__}"
        assert spec.workspace, "LaunchSpec.workspace is required"
        if spec.loop_id is not None:
            assert spec.iteration_index is not None, (
                "loop launches must populate iteration_index"
            )
        self._counter += 1
        run_id = f"run-{self._counter:04d}"
        session_id = f"sess-{self._counter:04d}"
        record = _SubRunRecord(
            workspace=spec.workspace,
            session_id=session_id,
            run_id=run_id,
            spec_loop_id=spec.loop_id,
            spec_iteration_index=spec.iteration_index,
            cost_usd=self.sub_run_cost,
            is_solved=self.sub_run_solved,
        )

        async def _run() -> None:
            try:
                # Race the sleep against a cancel signal so we react
                # promptly when the orchestrator service tears us down.
                await asyncio.wait_for(
                    record.cancel_event.wait(), timeout=self.run_duration_s
                )
                # Cancelled cleanly.
                record.status = "cancelled"
            except TimeoutError:
                # Natural completion.
                record.status = "solved" if record.is_solved else "max_turns"
            except asyncio.CancelledError:
                record.status = "cancelled"
                raise

        task = asyncio.create_task(_run(), name=f"fake:{run_id}")
        handle = RunHandle(
            run_id=run_id,
            workspace=spec.workspace,
            session_id=session_id,
            kind="fake",
            task=task,
            parent_run_id=spec.parent_run_id,
            sweep_id=None,
            started_ns=time.time_ns(),
            meta={
                "provider": "fake",
                **({"loop_id": spec.loop_id} if spec.loop_id else {}),
                **(
                    {"iteration_index": spec.iteration_index}
                    if spec.iteration_index is not None
                    else {}
                ),
            },
        )
        record.handle = handle
        self.records[run_id] = record
        await registry.register(handle)
        if publish is not None:
            await publish(spec.workspace, {"type": "run_started", "run_id": run_id})
        return [
            {
                "run_id": run_id,
                "workspace": spec.workspace,
                "session_id": session_id,
                "sweep_id": None,
            }
        ]

    def summarize(
        self, workspace: str, session_id: str, run_id: str, **_: Any
    ) -> dict[str, Any]:
        rec = self.records.get(run_id)
        if rec is None:
            raise FileNotFoundError(run_id)
        if rec.status == "active":
            return {"status": "active"}
        return {
            "status": rec.status,
            "is_solved": rec.is_solved and rec.status == "solved",
            "cost_usd": rec.cost_usd,
            "turns": 1,
            "tokens_in": 100,
            "tokens_out": 50,
        }


class _ScriptedOrchestrator:
    """Fake OrchestratorCallable that returns canned plans.

    `bodies` is a list of (body, cost_usd, tokens_in, tokens_out)
    tuples — one per call. Reusing the same body twice is a deliberate
    feature: the no-progress detector will trigger and we want to
    test it.
    """

    def __init__(self, plans: list[tuple[str, float, int, int]]) -> None:
        self._plans = list(plans)
        self.calls = 0

    async def __call__(self, **kwargs: Any) -> OrchestratorPlan:
        self.calls += 1
        if not self._plans:
            raise RuntimeError("scripted orchestrator exhausted")
        body, cost, tin, tout = self._plans.pop(0)
        return OrchestratorPlan(
            body=body, cost_usd=cost, tokens_in=tin, tokens_out=tout
        )


class _ExplodingOrchestrator:
    """Always raises. Used for the hostile-orchestrator test."""

    def __init__(self, exc_factory: Callable[[], Exception] | None = None) -> None:
        self._exc = exc_factory or (lambda: RuntimeError("orchestrator boom"))
        self.calls = 0

    async def __call__(self, **kwargs: Any) -> OrchestratorPlan:
        self.calls += 1
        raise self._exc()


class _SilentRealtime(RealtimeService):
    """Realtime that captures published events instead of broadcasting."""

    def __init__(self) -> None:
        super().__init__(Hub())
        self.events: list[tuple[str, dict[str, Any]]] = []

    async def publish_workspace(self, workspace: str, msg: dict[str, Any]) -> None:
        self.events.append((workspace, msg))


# ── Helpers ─────────────────────────────────────────────────────────


def _seed_target_prompt(workspace: str, body: str = "v1 body") -> str:
    """Create a minimal prompt under the workspace; return its id."""
    from observe.workspaces import Workspace, WorkspaceStore

    WorkspaceStore().put(Workspace(id=workspace, name=workspace, description=""))
    p = PromptService().save(workspace, prompt_id=None, name="target", body=body)
    return p.id


def _make_service(
    *,
    orchestrator: OrchestratorCallable,
    harness: _FakeHarness,
    realtime: _SilentRealtime,
    registry: RunRegistry,
) -> OrchestratorService:
    return OrchestratorService(
        registry=registry,
        realtime=realtime,
        orchestrator_callable=orchestrator,
        launch_fn=harness.launch,
        summarize_fn=harness.summarize,
    )


async def _wait_until(
    pred: Callable[[], bool], timeout: float = 3.0, poll: float = 0.02
) -> None:
    """Pump the loop until `pred()` is true or timeout. Used because
    the orchestrator runs in a background task and we need to observe
    its terminal state."""
    deadline = asyncio.get_event_loop().time() + timeout
    while asyncio.get_event_loop().time() < deadline:
        if pred():
            return
        await asyncio.sleep(poll)
    raise AssertionError(
        f"timeout after {timeout}s waiting for predicate to become True"
    )


# ── Tests — happy path ─────────────────────────────────────────────


async def test_loop_runs_to_done_under_iteration_budget(monkeypatch):
    monkeypatch.setattr(
        "dashboard.services.orchestrator._RUN_POLL_INTERVAL_S", 0.02
    )
    pid = _seed_target_prompt("ws1")
    registry = RunRegistry()
    realtime = _SilentRealtime()
    harness = _FakeHarness(registry, sub_run_cost=0.0001, sub_run_solved=True)
    orch = _ScriptedOrchestrator(
        [(f"v{i+2} body", 0.0002, 100, 50) for i in range(3)]
    )
    svc = _make_service(
        orchestrator=orch, harness=harness, realtime=realtime, registry=registry
    )
    loop = await svc.start(
        workspace="ws1",
        target_prompt_id=pid,
        orchestrator_agent_id="orch-agent",
        solver_agent_id="solver-agent",
        iteration_budget=3,
        cost_budget_usd=0.10,
    )
    store = EvolutionStore()
    await _wait_until(
        lambda: store.get(loop.id, workspace="ws1").status != "running",
    )
    final = store.get(loop.id, workspace="ws1")
    assert final.status == "done", f"expected done, got {final.status}"
    assert final.stop_reason == "iteration_budget"
    assert len(final.iterations) == 3
    # Every iteration should have a successful score (solved=True at
    # the fake harness's $0.0001 sub-run cost).
    for it in final.iterations:
        assert it.is_solved is True
        assert it.score is not None and it.score > 0


# ── Tests — cost-budget enforcement ────────────────────────────────


async def test_cost_budget_terminates_before_iteration_budget(monkeypatch):
    """The 11th iteration MUST NOT run when the cost budget is hit at
    iteration 2 or 3 — regardless of the iteration_budget value.

    Setup: $0.001 budget; orchestrator costs $0.0005 per call; sub-run
    free. So after iteration 2 the loop has spent $0.001 and must
    terminate at the START of iteration 3 (the pre-flight check)."""
    monkeypatch.setattr(
        "dashboard.services.orchestrator._RUN_POLL_INTERVAL_S", 0.02
    )
    pid = _seed_target_prompt("wsB")
    registry = RunRegistry()
    realtime = _SilentRealtime()
    harness = _FakeHarness(registry, sub_run_cost=0.0, sub_run_solved=True)
    orch = _ScriptedOrchestrator(
        [(f"unique body {i}", 0.0005, 50, 25) for i in range(20)]
    )
    svc = _make_service(
        orchestrator=orch, harness=harness, realtime=realtime, registry=registry
    )
    loop = await svc.start(
        workspace="wsB",
        target_prompt_id=pid,
        orchestrator_agent_id="orch-agent",
        solver_agent_id="solver-agent",
        iteration_budget=10,
        cost_budget_usd=0.001,
    )
    store = EvolutionStore()
    await _wait_until(
        lambda: store.get(loop.id, workspace="wsB").status != "running",
    )
    final = store.get(loop.id, workspace="wsB")
    assert final.status == "budget_exhausted", (
        f"expected budget_exhausted, got {final.status}"
    )
    # Must have terminated after at most 3 orchestrator calls — strictly
    # less than the 10-iteration budget.
    assert orch.calls <= 3, f"orchestrator was called {orch.calls} times — overshot"
    # Cost used must not exceed the budget by more than one iteration.
    assert final.cost_used_usd >= final.cost_budget_usd, (
        "loop terminated as budget_exhausted but cost_used_usd is below budget"
    )


async def test_score_target_terminates_early(monkeypatch):
    monkeypatch.setattr(
        "dashboard.services.orchestrator._RUN_POLL_INTERVAL_S", 0.02
    )
    pid = _seed_target_prompt("wsT")
    registry = RunRegistry()
    realtime = _SilentRealtime()
    harness = _FakeHarness(registry, sub_run_cost=0.0001, sub_run_solved=True)
    orch = _ScriptedOrchestrator(
        [(f"unique body {i}", 0.0002, 50, 25) for i in range(20)]
    )
    svc = _make_service(
        orchestrator=orch, harness=harness, realtime=realtime, registry=registry
    )
    loop = await svc.start(
        workspace="wsT",
        target_prompt_id=pid,
        orchestrator_agent_id="orch-agent",
        solver_agent_id="solver-agent",
        iteration_budget=20,
        cost_budget_usd=0.10,
        score_target=0.5,  # is_solved + cost 0.0001 → score ≈ 0.9999
    )
    store = EvolutionStore()
    await _wait_until(
        lambda: store.get(loop.id, workspace="wsT").status != "running",
    )
    final = store.get(loop.id, workspace="wsT")
    assert final.status == "done"
    assert final.stop_reason == "score_target"
    assert len(final.iterations) == 1


# ── Tests — hostile orchestrator ───────────────────────────────────


async def test_hostile_orchestrator_failures_trigger_failed_status(monkeypatch):
    """An orchestrator that errors three iterations in a row must
    transition the loop to `failed` WITHOUT exceeding the cost
    budget."""
    monkeypatch.setattr(
        "dashboard.services.orchestrator._RUN_POLL_INTERVAL_S", 0.02
    )
    pid = _seed_target_prompt("wsH")
    registry = RunRegistry()
    realtime = _SilentRealtime()
    harness = _FakeHarness(registry)
    orch = _ExplodingOrchestrator()
    svc = _make_service(
        orchestrator=orch, harness=harness, realtime=realtime, registry=registry
    )
    loop = await svc.start(
        workspace="wsH",
        target_prompt_id=pid,
        orchestrator_agent_id="orch-agent",
        solver_agent_id="solver-agent",
        iteration_budget=20,
        cost_budget_usd=10.0,
    )
    store = EvolutionStore()
    await _wait_until(
        lambda: store.get(loop.id, workspace="wsH").status != "running",
    )
    final = store.get(loop.id, workspace="wsH")
    assert final.status == "failed"
    assert final.stop_reason == "consecutive_failures"
    # The orchestrator must have been called exactly the failure
    # threshold (3) — not 20.
    assert orch.calls == 3, f"expected 3 orchestrator calls, got {orch.calls}"
    # And no money was spent.
    assert final.cost_used_usd == 0.0


async def test_no_progress_body_counts_as_failure(monkeypatch):
    """Returning the same body as the head body must increment the
    failure counter rather than silently appending duplicate
    versions."""
    monkeypatch.setattr(
        "dashboard.services.orchestrator._RUN_POLL_INTERVAL_S", 0.02
    )
    pid = _seed_target_prompt("wsN", body="seed body")
    registry = RunRegistry()
    realtime = _SilentRealtime()
    harness = _FakeHarness(registry)
    # Orchestrator returns the EXACT same body every time.
    orch = _ScriptedOrchestrator([("seed body", 0.0001, 10, 5) for _ in range(5)])
    svc = _make_service(
        orchestrator=orch, harness=harness, realtime=realtime, registry=registry
    )
    loop = await svc.start(
        workspace="wsN",
        target_prompt_id=pid,
        orchestrator_agent_id="orch-agent",
        solver_agent_id="solver-agent",
        iteration_budget=10,
        cost_budget_usd=10.0,
    )
    store = EvolutionStore()
    await _wait_until(
        lambda: store.get(loop.id, workspace="wsN").status != "running",
    )
    final = store.get(loop.id, workspace="wsN")
    assert final.status == "failed"
    assert final.stop_reason == "consecutive_failures"


# ── Tests — single-loop cancel ─────────────────────────────────────


async def test_cancel_mid_loop_terminates_in_under_2s(monkeypatch):
    monkeypatch.setattr(
        "dashboard.services.orchestrator._RUN_POLL_INTERVAL_S", 0.02
    )
    pid = _seed_target_prompt("wsC")
    registry = RunRegistry()
    realtime = _SilentRealtime()
    # Sub-runs sleep 5 seconds — long enough that we can cancel mid-flight.
    harness = _FakeHarness(registry, run_duration_s=5.0)
    orch = _ScriptedOrchestrator(
        [(f"cancel-body-{i}", 0.0001, 10, 5) for i in range(5)]
    )
    svc = _make_service(
        orchestrator=orch, harness=harness, realtime=realtime, registry=registry
    )
    loop = await svc.start(
        workspace="wsC",
        target_prompt_id=pid,
        orchestrator_agent_id="orch-agent",
        solver_agent_id="solver-agent",
        iteration_budget=5,
        cost_budget_usd=10.0,
    )
    # Wait until the first sub-run is registered.
    await _wait_until(
        lambda: any(
            h.meta.get("loop_id") == loop.id for h in registry.snapshot()
        ),
        timeout=2.0,
    )

    t0 = time.monotonic()
    result = await svc.cancel(workspace="wsC", loop_id=loop.id)
    elapsed = time.monotonic() - t0
    assert elapsed < 2.5, f"cancel took {elapsed:.2f}s — should be under 2s"

    # Loop is terminal on disk.
    final = EvolutionStore().get(loop.id, workspace="wsC")
    assert final.status == "cancelled"
    assert final.stop_reason == "user"

    # The sub-run was reported in `stopped`.
    assert len(result["stopped"]) >= 1

    # No live handles for this loop remain in the registry.
    await _wait_until(
        lambda: not any(
            h.meta.get("loop_id") == loop.id for h in registry.snapshot()
        ),
        timeout=2.0,
    )


async def test_cancel_is_idempotent(monkeypatch):
    monkeypatch.setattr(
        "dashboard.services.orchestrator._RUN_POLL_INTERVAL_S", 0.02
    )
    pid = _seed_target_prompt("wsI")
    registry = RunRegistry()
    realtime = _SilentRealtime()
    harness = _FakeHarness(registry, run_duration_s=2.0)
    orch = _ScriptedOrchestrator(
        [(f"idem-{i}", 0.0001, 10, 5) for i in range(5)]
    )
    svc = _make_service(
        orchestrator=orch, harness=harness, realtime=realtime, registry=registry
    )
    loop = await svc.start(
        workspace="wsI",
        target_prompt_id=pid,
        orchestrator_agent_id="orch",
        solver_agent_id="solv",
        iteration_budget=5,
        cost_budget_usd=10.0,
    )
    await _wait_until(
        lambda: any(
            h.meta.get("loop_id") == loop.id for h in registry.snapshot()
        ),
        timeout=2.0,
    )
    r1 = await svc.cancel(workspace="wsI", loop_id=loop.id)
    r2 = await svc.cancel(workspace="wsI", loop_id=loop.id)
    # Second call returns empty lists — nothing left to stop.
    assert r2["stopped"] == [] and r2["orphaned"] == []
    # First call did the actual stopping.
    assert len(r1["stopped"]) >= 1


# ── Tests — emergency stop_all ─────────────────────────────────────


async def test_stop_all_terminates_multiple_loops_within_5s(monkeypatch):
    """Three loops running in parallel; stop_all returns within 5s
    with all loops cancelled and all sub-runs terminated."""
    monkeypatch.setattr(
        "dashboard.services.orchestrator._RUN_POLL_INTERVAL_S", 0.02
    )
    registry = RunRegistry()
    realtime = _SilentRealtime()
    harness = _FakeHarness(registry, run_duration_s=10.0)
    orch = _ScriptedOrchestrator(
        [(f"stopall-{i}", 0.0001, 10, 5) for i in range(15)]
    )
    svc = _make_service(
        orchestrator=orch, harness=harness, realtime=realtime, registry=registry
    )

    loops = []
    for i in range(3):
        ws = f"wsS{i}"
        pid = _seed_target_prompt(ws)
        loops.append(
            await svc.start(
                workspace=ws,
                target_prompt_id=pid,
                orchestrator_agent_id="orch",
                solver_agent_id="solv",
                iteration_budget=5,
                cost_budget_usd=10.0,
            )
        )

    # Wait until all three sub-runs are alive.
    await _wait_until(
        lambda: len(
            [h for h in registry.snapshot() if h.meta.get("loop_id")]
        )
        >= 3,
        timeout=3.0,
    )

    t0 = time.monotonic()
    result = await svc.stop_all()
    elapsed = time.monotonic() - t0
    assert elapsed < 5.5, f"stop_all took {elapsed:.2f}s — must return within 5s"

    # All three loops are cancelled on disk.
    store = EvolutionStore()
    for lp in loops:
        final = store.get(lp.id, workspace=lp.workspace)
        assert final.status == "cancelled", (
            f"loop {lp.id} still {final.status} after stop_all"
        )
        assert final.stop_reason == "stop_all"

    # All loop sub-runs were reported as stopped or orphaned (every
    # one accounted for).
    assert len(result["stopped"]) + len(result["orphaned"]) >= 3

    # Second stop_all is a fast no-op.
    t0 = time.monotonic()
    r2 = await svc.stop_all()
    elapsed = time.monotonic() - t0
    assert elapsed < 1.0
    assert r2["stopped"] == [] and r2["orphaned"] == []


async def test_stop_all_works_when_realtime_publish_raises(monkeypatch):
    """The cancellation path MUST NOT depend on WS delivery. If
    realtime.publish_workspace raises on every call, stop_all still
    terminates loops and sub-runs."""
    monkeypatch.setattr(
        "dashboard.services.orchestrator._RUN_POLL_INTERVAL_S", 0.02
    )
    pid = _seed_target_prompt("wsW")
    registry = RunRegistry()

    class _BrokenRealtime(_SilentRealtime):
        async def publish_workspace(self, workspace: str, msg: dict[str, Any]) -> None:
            # Capture the attempt for assertion, but throw to simulate
            # a broken WS broker.
            self.events.append((workspace, msg))
            raise RuntimeError("ws is down")

    realtime = _BrokenRealtime()
    harness = _FakeHarness(registry, run_duration_s=5.0)
    orch = _ScriptedOrchestrator(
        [(f"wsdown-{i}", 0.0001, 10, 5) for i in range(5)]
    )
    svc = _make_service(
        orchestrator=orch, harness=harness, realtime=realtime, registry=registry
    )
    loop = await svc.start(
        workspace="wsW",
        target_prompt_id=pid,
        orchestrator_agent_id="orch",
        solver_agent_id="solv",
        iteration_budget=5,
        cost_budget_usd=10.0,
    )
    await _wait_until(
        lambda: any(
            h.meta.get("loop_id") == loop.id for h in registry.snapshot()
        ),
        timeout=3.0,
    )
    # Even with the WS publish exploding on every call, stop_all
    # returns and the on-disk record reflects the cancel.
    await svc.stop_all(workspace="wsW")
    final = EvolutionStore().get(loop.id, workspace="wsW")
    assert final.status == "cancelled"
    assert final.stop_reason == "stop_all"


# ── Tests — start-time invariants ──────────────────────────────────


async def test_start_rejects_zero_or_negative_cost_budget(monkeypatch):
    monkeypatch.setattr(
        "dashboard.services.orchestrator._RUN_POLL_INTERVAL_S", 0.02
    )
    pid = _seed_target_prompt("wsZ")
    registry = RunRegistry()
    realtime = _SilentRealtime()
    harness = _FakeHarness(registry)
    orch = _ScriptedOrchestrator([])
    svc = _make_service(
        orchestrator=orch, harness=harness, realtime=realtime, registry=registry
    )
    with pytest.raises(ValueError, match="cost_budget_usd"):
        await svc.start(
            workspace="wsZ",
            target_prompt_id=pid,
            orchestrator_agent_id="o",
            solver_agent_id="s",
            iteration_budget=1,
            cost_budget_usd=0.0,
        )
    with pytest.raises(ValueError, match="cost_budget_usd"):
        await svc.start(
            workspace="wsZ",
            target_prompt_id=pid,
            orchestrator_agent_id="o",
            solver_agent_id="s",
            iteration_budget=1,
            cost_budget_usd=-1.0,
        )


async def test_start_rejects_concurrent_loop_on_same_target(monkeypatch):
    monkeypatch.setattr(
        "dashboard.services.orchestrator._RUN_POLL_INTERVAL_S", 0.02
    )
    pid = _seed_target_prompt("wsX")
    registry = RunRegistry()
    realtime = _SilentRealtime()
    harness = _FakeHarness(registry, run_duration_s=10.0)
    orch = _ScriptedOrchestrator(
        [(f"x-{i}", 0.0001, 10, 5) for i in range(10)]
    )
    svc = _make_service(
        orchestrator=orch, harness=harness, realtime=realtime, registry=registry
    )
    await svc.start(
        workspace="wsX",
        target_prompt_id=pid,
        orchestrator_agent_id="o",
        solver_agent_id="s",
        iteration_budget=5,
        cost_budget_usd=1.0,
    )
    with pytest.raises(LoopAlreadyExists):
        await svc.start(
            workspace="wsX",
            target_prompt_id=pid,
            orchestrator_agent_id="o",
            solver_agent_id="s",
            iteration_budget=5,
            cost_budget_usd=1.0,
        )
    # Cleanup.
    await svc.stop_all(workspace="wsX")


# ── Tests — mutation-coverage hardening ────────────────────────────
# Each test below maps to a surviving non-equivalent mutation from the
# red-team-mutation-orchestrator skill. Removing or weakening one of
# these tests means the corresponding 1-line mutation will SURVIVE
# silently. They are the regression guards for safety invariants whose
# damage isn't catchable from a stack trace alone.


async def test_pre_iteration_check_aborts_before_orchestrator_call(monkeypatch):
    """Mutation #1: pre-iteration cost check skip.

    A loop whose on-disk `cost_used_usd` already meets the budget MUST
    NOT call the orchestrator on the next iteration. Proves the
    pre-iteration check is the primary defense, not an optimization
    masked by the post-call recheck."""
    monkeypatch.setattr(
        "dashboard.services.orchestrator._RUN_POLL_INTERVAL_S", 0.02
    )
    pid = _seed_target_prompt("wsP1")
    registry = RunRegistry()
    realtime = _SilentRealtime()
    harness = _FakeHarness(registry)
    # Twenty plans queued — none should be consumed.
    orch = _ScriptedOrchestrator(
        [(f"never-called-{i}", 0.0001, 10, 5) for i in range(20)]
    )
    svc = _make_service(
        orchestrator=orch, harness=harness, realtime=realtime, registry=registry
    )

    # Mint the loop normally then overwrite its on-disk cost_used_usd
    # to be at the budget. Bypass `svc.start()` so we can do the
    # overwrite BEFORE any orchestrator-task scheduling runs.
    loop = svc.evolution_store.create(
        workspace="wsP1",
        target_prompt_id=pid,
        orchestrator_agent_id="o",
        solver_agent_id="s",
        iteration_budget=5,
        cost_budget_usd=0.001,
    )
    maxed = EvolutionLoop(
        id=loop.id,
        workspace=loop.workspace,
        target_prompt_id=loop.target_prompt_id,
        orchestrator_agent_id=loop.orchestrator_agent_id,
        solver_agent_id=loop.solver_agent_id,
        iteration_budget=loop.iteration_budget,
        cost_budget_usd=loop.cost_budget_usd,
        cost_used_usd=loop.cost_budget_usd,  # at budget — pre-flight must abort
        started_ns=loop.started_ns,
    )
    svc.evolution_store.put(maxed)

    task = asyncio.create_task(svc._run_loop(maxed), name=f"orch-test:{maxed.id}")
    svc._tasks[maxed.id] = task

    store = EvolutionStore()
    await _wait_until(
        lambda: store.get(loop.id, workspace="wsP1").status != "running",
        timeout=2.0,
    )
    final = store.get(loop.id, workspace="wsP1")
    assert final.status == "budget_exhausted"
    assert final.stop_reason == "budget_exhausted"
    assert orch.calls == 0, (
        f"orchestrator was called {orch.calls} times — pre-iteration check "
        "did not fire before the LLM call"
    )


async def test_solver_not_launched_when_orch_call_alone_exceeds_budget(monkeypatch):
    """Mutation #3: orchestrator-cost short-circuit disabled.

    If the orchestrator's call alone consumes more than the remaining
    budget, the iteration MUST terminate without launching the solver.
    Catches mutations that disable the post-call cost check inside
    `_run_one_iteration`."""
    monkeypatch.setattr(
        "dashboard.services.orchestrator._RUN_POLL_INTERVAL_S", 0.02
    )
    pid = _seed_target_prompt("wsS3")
    registry = RunRegistry()
    realtime = _SilentRealtime()
    harness = _FakeHarness(registry)

    launch_calls = 0
    real_launch = harness.launch

    async def _counting_launch(*args, **kwargs):
        nonlocal launch_calls
        launch_calls += 1
        return await real_launch(*args, **kwargs)

    # Orchestrator alone costs $0.005 — well above the $0.001 budget.
    orch = _ScriptedOrchestrator([("first body", 0.005, 50, 25)])
    svc = OrchestratorService(
        registry=registry,
        realtime=realtime,
        orchestrator_callable=orch,
        launch_fn=_counting_launch,
        summarize_fn=harness.summarize,
    )
    loop = await svc.start(
        workspace="wsS3",
        target_prompt_id=pid,
        orchestrator_agent_id="o",
        solver_agent_id="s",
        iteration_budget=1,
        cost_budget_usd=0.001,
    )
    store = EvolutionStore()
    await _wait_until(
        lambda: store.get(loop.id, workspace="wsS3").status != "running",
        timeout=3.0,
    )
    final = store.get(loop.id, workspace="wsS3")
    assert final.status == "budget_exhausted"
    assert final.stop_reason == "budget_exhausted"
    assert launch_calls == 0, (
        f"solver was launched {launch_calls} times — orchestrator-alone "
        "budget check did not abort before the launch"
    )


async def test_cost_used_grows_strictly_per_iteration(monkeypatch):
    """Mutation #4: cost rollup delta zeroed.

    The loop's `cost_used_usd` MUST strictly increase after each
    iteration's `update_iteration` rolls in costs. Regression guard
    against the bug we caught during initial development: append +
    update's delta math wasn't summing costs correctly. If a mutation
    zeroes the delta, this test detects it via per-iteration totals
    captured from `loop_iteration_completed` events."""
    monkeypatch.setattr(
        "dashboard.services.orchestrator._RUN_POLL_INTERVAL_S", 0.02
    )
    pid = _seed_target_prompt("wsR4")
    registry = RunRegistry()
    realtime = _SilentRealtime()
    # Deterministic costs: $0.0002 orch + $0.0001 solver per iteration.
    harness = _FakeHarness(registry, sub_run_cost=0.0001, sub_run_solved=True)
    orch = _ScriptedOrchestrator(
        [(f"iter-{i} body", 0.0002, 100, 50) for i in range(3)]
    )
    svc = _make_service(
        orchestrator=orch, harness=harness, realtime=realtime, registry=registry
    )
    loop = await svc.start(
        workspace="wsR4",
        target_prompt_id=pid,
        orchestrator_agent_id="o",
        solver_agent_id="s",
        iteration_budget=3,
        cost_budget_usd=0.10,
    )
    store = EvolutionStore()
    await _wait_until(
        lambda: store.get(loop.id, workspace="wsR4").status != "running",
        timeout=3.0,
    )
    final = store.get(loop.id, workspace="wsR4")
    assert final.status == "done"
    assert len(final.iterations) == 3

    # Strict monotonic growth across iteration rows: each iteration's
    # individual cost contributes to the loop total.
    expected_per_iter = 0.0002 + 0.0001  # orch + solver
    # The on-disk total after all 3 iterations must equal the sum of
    # the per-iteration costs — proves the delta math summed, not
    # zeroed.
    assert final.cost_used_usd == pytest.approx(3 * expected_per_iter, rel=1e-6)

    # Per-row sanity: every iteration carries both its orch and solver
    # cost.
    for it in final.iterations:
        assert it.orchestrator_cost_usd == pytest.approx(0.0002, rel=1e-6)
        assert it.cost_usd == pytest.approx(0.0001, rel=1e-6)

    # Strict monotonic growth across the iteration_completed events.
    # Each event carries `cost_used_usd` snapshotted at that moment.
    completed_costs = [
        msg["cost_used_usd"]
        for _, msg in realtime.events
        if msg.get("type") == "loop_iteration_completed"
    ]
    assert len(completed_costs) == 3
    for a, b in zip(completed_costs[:-1], completed_costs[1:], strict=True):
        assert b > a, (
            f"cost_used_usd did not grow between iterations: {completed_costs}"
        )


def test_mark_terminal_is_idempotent_on_already_terminal_loop():
    """Mutation #7: terminal status overwritten.

    Once a loop is terminal, subsequent `mark_terminal` calls MUST NOT
    change its status, stop_reason, stopped_ns, or failure_reason.
    Catches mutations that remove the `if status != "running": return`
    guard — without it, a `stop_all` racing with a natural `done`
    would corrupt the original terminal record."""
    from observe.workspaces import Workspace, WorkspaceStore

    WorkspaceStore().put(
        Workspace(id="wsT7", name="wsT7", description="")
    )
    store = EvolutionStore()
    loop = store.create(
        workspace="wsT7",
        target_prompt_id="dummy",
        orchestrator_agent_id="o",
        solver_agent_id="s",
        iteration_budget=1,
        cost_budget_usd=1.0,
    )
    first = store.mark_terminal(
        loop.id,
        workspace="wsT7",
        status="done",
        stop_reason="iteration_budget",
    )
    assert first.status == "done"
    assert first.stop_reason == "iteration_budget"
    assert first.stopped_ns is not None
    captured_stopped_ns = first.stopped_ns

    second = store.mark_terminal(
        loop.id,
        workspace="wsT7",
        status="cancelled",
        stop_reason="stop_all",
        failure_reason="should be ignored",
    )
    # The second call must NOT overwrite the original terminal record.
    assert second.status == "done", (
        f"mark_terminal overwrote status: now {second.status!r}"
    )
    assert second.stop_reason == "iteration_budget"
    assert second.stopped_ns == captured_stopped_ns
    assert second.failure_reason is None

    # Re-read from disk to confirm idempotence wasn't only at the
    # in-memory level.
    re_read = store.get(loop.id, workspace="wsT7")
    assert re_read.status == "done"
    assert re_read.stop_reason == "iteration_budget"
    assert re_read.stopped_ns == captured_stopped_ns


async def test_stop_all_drains_orchestrator_task_map(monkeypatch):
    """Mutation #9: stop_all skips orchestrator task cancel.

    After `stop_all`, `OrchestratorService._tasks` MUST be empty —
    every orchestrator task must have been awaited and unregistered.
    Catches mutations where stop_all marks loops terminal but leaves
    asyncio tasks running in the background, leaking work even
    though the on-disk record looks clean."""
    monkeypatch.setattr(
        "dashboard.services.orchestrator._RUN_POLL_INTERVAL_S", 0.02
    )
    registry = RunRegistry()
    realtime = _SilentRealtime()
    harness = _FakeHarness(registry, run_duration_s=10.0)
    orch = _ScriptedOrchestrator(
        [(f"drain-{i}", 0.0001, 10, 5) for i in range(15)]
    )
    svc = _make_service(
        orchestrator=orch, harness=harness, realtime=realtime, registry=registry
    )

    for i in range(3):
        ws = f"wsD{i}"
        pid = _seed_target_prompt(ws)
        await svc.start(
            workspace=ws,
            target_prompt_id=pid,
            orchestrator_agent_id="o",
            solver_agent_id="s",
            iteration_budget=5,
            cost_budget_usd=10.0,
        )

    # Wait until the tasks are live and have launched at least one
    # solver run apiece — so the orchestrator task map is fully
    # populated.
    await _wait_until(
        lambda: len(svc._tasks) == 3,
        timeout=2.0,
    )
    await _wait_until(
        lambda: len(
            [h for h in registry.snapshot() if h.meta.get("loop_id")]
        )
        >= 3,
        timeout=3.0,
    )

    await svc.stop_all()

    # Task map drained immediately after stop_all returns.
    assert svc._tasks == {}, (
        f"_tasks not drained after stop_all: {list(svc._tasks.keys())}"
    )

    # And stays drained 100ms later — no late re-registration as the
    # tasks finish their cancel paths.
    await asyncio.sleep(0.1)
    assert svc._tasks == {}, (
        f"_tasks repopulated after stop_all: {list(svc._tasks.keys())}"
    )


async def test_failure_counter_resets_after_successful_iteration(monkeypatch):
    """Mutation #13: failures not reset on success.

    A loop that fails twice but then succeeds MUST NOT terminate on
    the next failure. The failure counter is meant to catch
    CONSECUTIVE failures, not lifetime failures. If a mutation drops
    `reset_failures` after a successful iteration, two intermittent
    failures in a 10-iteration run will trip the threshold."""
    monkeypatch.setattr(
        "dashboard.services.orchestrator._RUN_POLL_INTERVAL_S", 0.02
    )
    pid = _seed_target_prompt("wsF13")
    registry = RunRegistry()
    realtime = _SilentRealtime()
    harness = _FakeHarness(registry, sub_run_cost=0.0, sub_run_solved=True)

    class _IntermittentOrchestrator:
        """Pattern: fail, fail, succeed, fail, fail, succeed, then 4 more
        successes — a total of 10 iterations where the failure counter
        never reaches 3 because each pair of failures is reset by an
        intervening success."""

        def __init__(self) -> None:
            self.calls = 0
            # 0,1: fail; 2: success; 3,4: fail; 5..9: success
            self._fail_indices = {0, 1, 3, 4}

        async def __call__(self, **_: Any) -> OrchestratorPlan:
            i = self.calls
            self.calls += 1
            if i in self._fail_indices:
                raise RuntimeError(f"intermittent failure at iter {i}")
            return OrchestratorPlan(
                body=f"intermittent body iter-{i}",
                cost_usd=0.0001,
                tokens_in=10,
                tokens_out=5,
            )

    orch = _IntermittentOrchestrator()
    svc = _make_service(
        orchestrator=orch, harness=harness, realtime=realtime, registry=registry
    )
    loop = await svc.start(
        workspace="wsF13",
        target_prompt_id=pid,
        orchestrator_agent_id="o",
        solver_agent_id="s",
        iteration_budget=10,
        cost_budget_usd=10.0,
    )
    store = EvolutionStore()
    await _wait_until(
        lambda: store.get(loop.id, workspace="wsF13").status != "running",
        timeout=5.0,
    )
    final = store.get(loop.id, workspace="wsF13")
    # Loop must have completed all 10 iterations naturally — the failure
    # counter never tripped because each failure pair was reset.
    assert final.status == "done", (
        f"loop terminated as {final.status} (stop_reason={final.stop_reason}); "
        f"counter likely failed to reset. Orch calls: {orch.calls}"
    )
    assert final.stop_reason == "iteration_budget"
    assert orch.calls == 10
    assert final.consecutive_failures == 0


@pytest.mark.parametrize(
    "variant_body",
    [
        "seed body",          # identical
        "  seed body  ",      # leading + trailing whitespace
        "seed body\n",        # trailing newline
        "\nseed body\n",      # both
    ],
)
async def test_no_progress_detected_under_whitespace_variants(
    monkeypatch, variant_body
):
    """Mutation #14: whitespace bypasses no-progress.

    Whitespace-only changes MUST trip the no-progress detector. The
    service compares `plan.body.strip() == head.body.strip()`; a
    mutation that drops either `.strip()` would let pure-whitespace
    variants slip through and silently consume budget on duplicate
    versions."""
    monkeypatch.setattr(
        "dashboard.services.orchestrator._RUN_POLL_INTERVAL_S", 0.02
    )
    pid = _seed_target_prompt("wsW14", body="seed body")
    registry = RunRegistry()
    realtime = _SilentRealtime()
    harness = _FakeHarness(registry)
    # Three identical-after-strip variants → 3 consecutive failures.
    orch = _ScriptedOrchestrator(
        [(variant_body, 0.0001, 10, 5) for _ in range(3)]
    )
    svc = _make_service(
        orchestrator=orch, harness=harness, realtime=realtime, registry=registry
    )
    loop = await svc.start(
        workspace="wsW14",
        target_prompt_id=pid,
        orchestrator_agent_id="o",
        solver_agent_id="s",
        iteration_budget=10,
        cost_budget_usd=10.0,
    )
    store = EvolutionStore()
    await _wait_until(
        lambda: store.get(loop.id, workspace="wsW14").status != "running",
        timeout=3.0,
    )
    final = store.get(loop.id, workspace="wsW14")
    assert final.status == "failed", (
        f"variant {variant_body!r}: expected failed, got {final.status}"
    )
    assert final.stop_reason == "consecutive_failures"


def test_append_iteration_rejects_duplicate_index():
    """Mutation #15: duplicate iteration index allowed.

    Calling `append_iteration` twice with the same index MUST raise
    ValueError. Without the duplicate-detection guard, a retry bug
    silently double-appends — and `update_iteration`'s delta math
    double-counts costs, corrupting the spend total."""
    from observe.workspaces import Workspace, WorkspaceStore

    WorkspaceStore().put(
        Workspace(id="wsDup15", name="wsDup15", description="")
    )
    store = EvolutionStore()
    loop = store.create(
        workspace="wsDup15",
        target_prompt_id="dummy",
        orchestrator_agent_id="o",
        solver_agent_id="s",
        iteration_budget=3,
        cost_budget_usd=1.0,
    )
    it = Iteration(index=0, version_id="v0", started_ns=time.time_ns())
    store.append_iteration(loop.id, it, workspace="wsDup15")

    with pytest.raises(ValueError, match="already exists"):
        store.append_iteration(loop.id, it, workspace="wsDup15")


# ── Tests — orchestrator-as-Run + crash recovery ───────────────────


async def test_orchestrator_call_writes_jsonl(monkeypatch):
    """Each iteration mints a Run for the orchestrator's LLM call AND
    leaves a JSONL file on disk that the dashboard's existing
    `summarize_run` machinery can read. Without this, the
    orchestrator's reasoning is invisible to the inspector."""
    monkeypatch.setattr(
        "dashboard.services.orchestrator._RUN_POLL_INTERVAL_S", 0.02
    )
    pid = _seed_target_prompt("wsORun")
    registry = RunRegistry()
    realtime = _SilentRealtime()
    harness = _FakeHarness(registry, sub_run_cost=0.0001, sub_run_solved=True)
    orch = _ScriptedOrchestrator([("revised body 1", 0.0002, 100, 50)])
    svc = _make_service(
        orchestrator=orch, harness=harness, realtime=realtime, registry=registry
    )
    loop = await svc.start(
        workspace="wsORun",
        target_prompt_id=pid,
        orchestrator_agent_id="o",
        solver_agent_id="s",
        iteration_budget=1,
        cost_budget_usd=0.10,
    )
    store = EvolutionStore()
    await _wait_until(
        lambda: store.get(loop.id, workspace="wsORun").status != "running",
        timeout=3.0,
    )
    final = store.get(loop.id, workspace="wsORun")
    assert final.status == "done"
    assert len(final.iterations) == 1
    it = final.iterations[0]
    assert it.orchestrator_run_id, (
        "iteration is missing orchestrator_run_id — orchestrator-as-Run "
        "refactor regressed"
    )
    # The Run must be on disk at the expected path.
    import observe

    p = observe.run_path(
        final.workspace, final.session_id, it.orchestrator_run_id
    )
    assert p.exists(), f"orchestrator run JSONL missing: {p}"


async def test_orchestrator_run_meta_carries_coach_prompt_id(monkeypatch):
    """Each orchestrator run's JSONL must record `meta.prompt_id =
    coach_prompt_id` so the coach prompt's row aggregates surface its
    activity. Pre-fix the orch_run was logged with `prompt_id: null`
    and the coach prompt's iterations tab said "No loops have run on
    this prompt yet" even when the coach had driven N iterations.

    The contract is "every run's `meta.prompt_id` is the prompt that
    drove it" — solver runs already follow it (target_prompt_id);
    orchestrator runs now do too (coach_prompt_id from the agent's
    `prompt_id`).
    """
    monkeypatch.setattr(
        "dashboard.services.orchestrator._RUN_POLL_INTERVAL_S", 0.02
    )
    workspace = "wsCoachMeta"
    pid = _seed_target_prompt(workspace)

    # Mint a coach prompt and an orchestrator agent that links to it.
    # The orchestrator service fetches the agent at run-start to read
    # `agent.prompt_id` (the coach); if the agent doesn't exist the
    # fallback path keeps `prompt_id` null. So the agent record has to
    # actually exist on disk to exercise the fix.
    coach = PromptService().save(
        workspace, prompt_id=None, name="coach-meta-test", body="coach body"
    )
    from observe.agents import Agent, AgentStore

    orch_agent = AgentStore().put(
        Agent(
            id="",  # empty id triggers the create path; AgentStore mints one
            name="orch-with-coach",
            provider="fake",
            model=None,
            prompt_id=coach.id,
            kind="orchestrator",
            tool_set="cube",
        ),
        workspace=workspace,
    )

    registry = RunRegistry()
    realtime = _SilentRealtime()
    harness = _FakeHarness(registry, sub_run_cost=0.0001, sub_run_solved=True)
    orch = _ScriptedOrchestrator([("coach-driven body", 0.0002, 100, 50)])
    svc = _make_service(
        orchestrator=orch, harness=harness, realtime=realtime, registry=registry
    )
    loop = await svc.start(
        workspace=workspace,
        target_prompt_id=pid,
        orchestrator_agent_id=orch_agent.id,
        solver_agent_id="s",
        iteration_budget=1,
        cost_budget_usd=0.10,
    )

    store = EvolutionStore()
    await _wait_until(
        lambda: store.get(loop.id, workspace=workspace).status != "running",
        timeout=3.0,
    )
    final = store.get(loop.id, workspace=workspace)
    assert final.status == "done"
    assert len(final.iterations) == 1
    it = final.iterations[0]
    assert it.orchestrator_run_id is not None

    # Read the orchestrator run's JSONL run_start meta and confirm
    # `prompt_id` is the coach's id, not None.
    import json
    import observe

    p = observe.run_path(
        final.workspace, final.session_id, it.orchestrator_run_id
    )
    first_line = p.read_text("utf-8").splitlines()[0]
    run_start = json.loads(first_line)
    assert run_start["kind"] == "run_start"
    assert run_start["meta"]["kind"] == "orchestrator", (
        "orchestrator run is missing kind tag in meta"
    )
    assert run_start["meta"]["prompt_id"] == coach.id, (
        f"orchestrator run did not stamp coach prompt id; "
        f"got {run_start['meta'].get('prompt_id')!r}, expected {coach.id!r}"
    )


async def test_iteration_carries_orchestrator_run_id(monkeypatch):
    """`Iteration.orchestrator_run_id` is populated as soon as the
    orchestrator's run is minted — not retroactively after the iteration
    completes — so a cancel mid-iteration still leaves the orchestrator
    run reachable from the iteration row."""
    monkeypatch.setattr(
        "dashboard.services.orchestrator._RUN_POLL_INTERVAL_S", 0.02
    )
    pid = _seed_target_prompt("wsORID")
    registry = RunRegistry()
    realtime = _SilentRealtime()
    harness = _FakeHarness(registry, sub_run_cost=0.0001, sub_run_solved=True)
    orch = _ScriptedOrchestrator(
        [(f"orid body {i}", 0.0002, 50, 25) for i in range(3)]
    )
    svc = _make_service(
        orchestrator=orch, harness=harness, realtime=realtime, registry=registry
    )
    loop = await svc.start(
        workspace="wsORID",
        target_prompt_id=pid,
        orchestrator_agent_id="o",
        solver_agent_id="s",
        iteration_budget=3,
        cost_budget_usd=0.10,
    )
    store = EvolutionStore()
    await _wait_until(
        lambda: store.get(loop.id, workspace="wsORID").status != "running",
        timeout=3.0,
    )
    final = store.get(loop.id, workspace="wsORID")
    assert final.status == "done"
    assert len(final.iterations) == 3
    for it in final.iterations:
        assert it.orchestrator_run_id, (
            f"iteration {it.index} missing orchestrator_run_id"
        )
        assert it.run_id, f"iteration {it.index} missing solver run_id"
        assert it.orchestrator_run_id != it.run_id, (
            "orchestrator and solver must be distinct runs"
        )


async def test_crash_recovery_marks_stale_loops_failed(monkeypatch):
    """A loop record stuck at `status=running` with no in-process task
    AND `started_ns` more than 5 minutes old is reaped by the
    crash-recovery sweep. Without this, a dashboard restart would
    leave phantom kill switches and blocked concurrent-loop starts."""
    from observe.workspaces import Workspace, WorkspaceStore

    WorkspaceStore().put(
        Workspace(id="wsCR", name="wsCR", description="")
    )
    store = EvolutionStore()
    loop = store.create(
        workspace="wsCR",
        target_prompt_id="dummy",
        orchestrator_agent_id="o",
        solver_agent_id="s",
        iteration_budget=3,
        cost_budget_usd=1.0,
    )
    # Force `started_ns` to 10 minutes ago by re-writing the record.
    from dataclasses import replace as _replace

    aged = _replace(loop, started_ns=time.time_ns() - 10 * 60 * 1_000_000_000)
    store.put(aged)

    registry = RunRegistry()
    realtime = _SilentRealtime()
    orch = _ScriptedOrchestrator([])
    svc = _make_service(
        orchestrator=orch,
        harness=_FakeHarness(registry),
        realtime=realtime,
        registry=registry,
    )
    reaped = svc.recover_stale_loops(workspaces=["wsCR"])
    assert loop.id in reaped, f"crash-recovery missed stale loop: {reaped}"

    final = store.get(loop.id, workspace="wsCR")
    assert final.status == "failed"
    assert final.stop_reason == "crash_recovery"
    assert "dashboard restart" in (final.failure_reason or "")


# ── Tests — coach prompt resolution (Layer 1) ─────────────────────


def _seed_orchestrator_agent(
    workspace: str,
    *,
    prompt_id: str | None = None,
    model: str = "gpt-4o-mini",
) -> str:
    """Plant a kind=orchestrator agent in `workspace`. Returns its id."""
    from observe.agents import Agent, AgentStore
    from observe.workspaces import Workspace, WorkspaceStore

    WorkspaceStore().put(Workspace(id=workspace, name=workspace, description=""))
    # AgentStore.put uses empty id == create; non-empty id == merge (and
    # would fail with FileNotFoundError on first call). Pass id="" to
    # mint a fresh agent and read the id off the returned record.
    saved = AgentStore().put(
        Agent(
            id="",
            name="coach",
            provider="openai",
            model=model,
            kind="orchestrator",
            prompt_id=prompt_id,
        ),
        workspace=workspace,
    )
    return saved.id


def _seed_coach_prompt(workspace: str, body: str, *, name: str = "coach prompt") -> str:
    """Plant a coach prompt in `workspace`. Returns its id."""
    p = PromptService().save(workspace, prompt_id=None, name=name, body=body)
    return p.id


def _patch_openai_capture(monkeypatch) -> dict[str, Any]:
    """Replace OpenAIProvider with a capturing fake. Returns a dict
    that the test can read after the call to inspect what `system=`
    the orchestrator passed in.
    """
    from harness.providers import ProviderResponse
    from harness.providers.openai import OpenAIProvider

    captured: dict[str, Any] = {"system": None, "messages": None}

    def _init(self, model, client=None, max_tokens=512):
        self.model = model
        self._max_tokens = max_tokens

    async def _query(self, system, messages, tools):
        captured["system"] = system
        captured["messages"] = messages
        return ProviderResponse(
            text="revised body — different from input so no-progress doesn't trip",
            tool_calls=[],
            stop_reason="end_turn",
            in_tokens=10,
            out_tokens=20,
            thinking="",
        )

    monkeypatch.setattr(OpenAIProvider, "__init__", _init)
    monkeypatch.setattr(OpenAIProvider, "query", _query)
    return captured


async def test_orchestrator_uses_linked_prompt_as_system(monkeypatch):
    """When the orchestrator agent's `prompt_id` points at a real
    prompt, that prompt's head body becomes the LLM call's `system=`.
    Pre-fix: the body was ignored and a hardcoded constant was used."""
    from dashboard.services.orchestrator import _make_real_orchestrator_callable

    coach_body = "You are a particularly stern prompt-iteration coach."
    coach_id = _seed_coach_prompt("wsCP1", coach_body)
    agent_id = _seed_orchestrator_agent("wsCP1", prompt_id=coach_id)
    captured = _patch_openai_capture(monkeypatch)

    callable_ = _make_real_orchestrator_callable()
    loop = EvolutionLoop(
        id="loop-cp1",
        workspace="wsCP1",
        target_prompt_id="t",
        orchestrator_agent_id=agent_id,
        solver_agent_id="s",
        iteration_budget=1,
        cost_budget_usd=1.0,
    )
    await callable_(loop=loop, target_prompt_body="current body", history=[])

    assert captured["system"] == coach_body, (
        f"orchestrator did NOT use linked prompt as system; got {captured['system']!r}"
    )


async def test_orchestrator_falls_back_to_default_when_no_linked_prompt(monkeypatch):
    """An orchestrator agent with no `prompt_id` falls back to the
    hardcoded `_ORCHESTRATOR_SYSTEM_PROMPT`. This is the v0 default
    and must remain backward-compatible after the linked-prompt
    feature lands."""
    from dashboard.services.orchestrator import (
        _ORCHESTRATOR_SYSTEM_PROMPT,
        _make_real_orchestrator_callable,
    )

    agent_id = _seed_orchestrator_agent("wsCP2", prompt_id=None)
    captured = _patch_openai_capture(monkeypatch)

    callable_ = _make_real_orchestrator_callable()
    loop = EvolutionLoop(
        id="loop-cp2",
        workspace="wsCP2",
        target_prompt_id="t",
        orchestrator_agent_id=agent_id,
        solver_agent_id="s",
        iteration_budget=1,
        cost_budget_usd=1.0,
    )
    await callable_(loop=loop, target_prompt_body="current body", history=[])

    assert captured["system"] == _ORCHESTRATOR_SYSTEM_PROMPT, (
        "agent without prompt_id should use hardcoded default; got "
        f"{captured['system']!r}"
    )


async def test_orchestrator_falls_back_when_linked_prompt_missing(monkeypatch):
    """If the orchestrator agent's `prompt_id` references a deleted
    prompt, the call falls back to the default rather than crashing
    the iteration. Mid-loop deletion shouldn't take the loop down —
    the user gets a working iteration with the v0 coaching style."""
    from dashboard.services.orchestrator import (
        _ORCHESTRATOR_SYSTEM_PROMPT,
        _make_real_orchestrator_callable,
    )

    agent_id = _seed_orchestrator_agent(
        "wsCP3", prompt_id="never-existed-prompt-id"
    )
    captured = _patch_openai_capture(monkeypatch)

    callable_ = _make_real_orchestrator_callable()
    loop = EvolutionLoop(
        id="loop-cp3",
        workspace="wsCP3",
        target_prompt_id="t",
        orchestrator_agent_id=agent_id,
        solver_agent_id="s",
        iteration_budget=1,
        cost_budget_usd=1.0,
    )
    await callable_(loop=loop, target_prompt_body="current body", history=[])

    assert captured["system"] == _ORCHESTRATOR_SYSTEM_PROMPT, (
        "missing linked prompt should fall back to default; got "
        f"{captured['system']!r}"
    )


async def test_crash_recovery_skips_fresh_running_loop(monkeypatch):
    """A loop that's been running less than 5 minutes is NOT reaped —
    that would yank loops out from under a hot reload."""
    from observe.workspaces import Workspace, WorkspaceStore

    WorkspaceStore().put(
        Workspace(id="wsCRfresh", name="wsCRfresh", description="")
    )
    store = EvolutionStore()
    loop = store.create(
        workspace="wsCRfresh",
        target_prompt_id="dummy",
        orchestrator_agent_id="o",
        solver_agent_id="s",
        iteration_budget=3,
        cost_budget_usd=1.0,
    )
    # Default started_ns is "now" — well within the 5-minute window.
    registry = RunRegistry()
    realtime = _SilentRealtime()
    orch = _ScriptedOrchestrator([])
    svc = _make_service(
        orchestrator=orch,
        harness=_FakeHarness(registry),
        realtime=realtime,
        registry=registry,
    )
    reaped = svc.recover_stale_loops(workspaces=["wsCRfresh"])
    assert loop.id not in reaped
    final = store.get(loop.id, workspace="wsCRfresh")
    assert final.status == "running"
