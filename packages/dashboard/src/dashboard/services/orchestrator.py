"""Orchestrator service — drives evolution loops.

A loop is one async task per `EvolutionLoop` record:

    plan → write version → launch solver → await terminal → score
                          ↑                                    │
                          └────── repeat until budget hit ─────┘

The service holds two invariants that everything else hangs from:

1. **No iteration ever runs without a fresh budget check.** Step 0 of the
   loop body re-reads the on-disk loop record and aborts to a terminal
   state if `cost_used_usd >= cost_budget_usd`, the iteration budget is
   exhausted, or the status has flipped to non-`running` (someone hit
   STOP). This check lives BEFORE any LLM call so a hostile orchestrator
   can't bypass it.

2. **Stop semantics never depend on the loop's own task state.** `cancel`
   and `stop_all` write the terminal status to disk first, walk
   `RunRegistry.snapshot()` to terminate sub-runs, and only then ask the
   loop's `asyncio.Task` to cancel. A bug in the loop body cannot wedge
   the kill switch.

The orchestrator's LLM call is delegated to an `OrchestratorCallable`
injected at construction. Production wires it to a real provider; tests
inject a deterministic fake. This keeps the service body free of
provider details and makes the cost-budget tests reproducible.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Protocol

import observe
from observe.evolution import (
    EvolutionLoop,
    EvolutionStore,
    Iteration,
    LoopStatus,
    StopReason,
)
from observe.prompts import PromptStore

from dashboard.control import LaunchSpec, RunHandle, RunRegistry, launch
from dashboard.services.realtime import RealtimeService

# How long we'll wait for a single sub-run handle to cancel cooperatively
# before falling through to a hard kill. Shorter than the outer stop_all
# timeout (5s) so a process-per-handle fan-out can complete inside that
# budget. Used by both `cancel()` and `stop_all()`.
_PER_HANDLE_CANCEL_TIMEOUT_S = 2.0
# Hard outer timeout on stop_all. The route MUST return inside ~6s wall
# clock; everything left after this is reported in the `orphaned` list
# and the user knows something resisted termination.
_STOP_ALL_TIMEOUT_S = 5.0
# Polling cadence while waiting for a sub-run to terminate. Short enough
# that cancellation is felt within ~2s; long enough to not hammer the
# JSONL.
_RUN_POLL_INTERVAL_S = 2.0
# How many failed iterations in a row before we transition the loop to
# `failed`. Failure = orchestrator error, sub-run errored, OR the
# orchestrator returned the same body as the previous head (no-progress
# loop).
_MAX_CONSECUTIVE_FAILURES = 3
# Crash-recovery sweep: any on-disk loop with `status="running"` AND no
# in-process task tracking it AND `started_ns` more than this many ns
# ago is auto-marked as `failed` with stop_reason="crash_recovery".
# Long enough that a hot reload doesn't reap a genuinely-running loop;
# short enough that the user doesn't see phantom loops after a restart.
_STALE_LOOP_THRESHOLD_NS = 5 * 60 * 1_000_000_000  # 5 minutes


@dataclass(frozen=True)
class OrchestratorPlan:
    """One orchestrator LLM call's output."""

    body: str
    cost_usd: float
    tokens_in: int
    tokens_out: int


class OrchestratorCallable(Protocol):
    """Pluggable LLM call.

    Returns the proposed new prompt body and the call's cost / tokens.
    The service captures these into `Iteration.orchestrator_cost_usd`
    and rolls them into the loop's running totals.

    `run` is the orchestrator's own JSONL `Run` minted by the service
    BEFORE this callable fires. The production callable writes a
    `model_response` event into it carrying the LLM's response text +
    token counts so the dashboard inspector can render the
    orchestrator's reasoning. Test fakes may ignore `run` (they don't
    need to leave a JSONL trail).
    """

    async def __call__(
        self,
        *,
        loop: EvolutionLoop,
        target_prompt_body: str,
        history: list[Iteration],
        run: observe.Run | None = None,
    ) -> OrchestratorPlan: ...


class LoopNotFound(Exception):
    pass


class LoopAlreadyExists(Exception):
    """A `running` loop already targets the same prompt."""


class OrchestratorService:
    def __init__(
        self,
        *,
        registry: RunRegistry,
        realtime: RealtimeService,
        prompt_store: PromptStore | None = None,
        evolution_store: EvolutionStore | None = None,
        orchestrator_callable: OrchestratorCallable,
        # Test seam: by default `launch` from dashboard.control. Tests
        # can substitute a no-network stub.
        launch_fn: Callable[..., Awaitable[list[dict[str, Any]]]] = launch,
        # Test seam for the run-summary read.
        summarize_fn: Callable[..., dict[str, Any]] = observe.summarize_run,
    ) -> None:
        self.registry = registry
        self.realtime = realtime
        self.prompt_store = prompt_store or PromptStore()
        self.evolution_store = evolution_store or EvolutionStore()
        self._orchestrator = orchestrator_callable
        self._launch_fn = launch_fn
        self._summarize_fn = summarize_fn
        # `loop_id → asyncio.Task`. Source of truth for "what's running."
        # Cleaned up by `_run_loop`'s finally block.
        self._tasks: dict[str, asyncio.Task[None]] = {}

    # ── Public API ──────────────────────────────────────────────────

    async def start(
        self,
        *,
        workspace: str,
        target_prompt_id: str,
        orchestrator_agent_id: str,
        solver_agent_id: str,
        iteration_budget: int,
        cost_budget_usd: float,
        score_target: float | None = None,
    ) -> EvolutionLoop:
        # Refuse to start a second loop on the same target — race-free
        # because the workspace_write_lock inside `create` would still
        # mint a new id, but business-wise we don't want concurrent
        # loops fighting over `head_version_id` of the same prompt.
        for existing in self.evolution_store.list(workspace=workspace):
            if existing.target_prompt_id == target_prompt_id and existing.status == "running":
                raise LoopAlreadyExists(
                    f"loop {existing.id} is already running on prompt {target_prompt_id}"
                )

        # Mint a session up-front so every artifact a loop produces —
        # orchestrator runs, solver runs — lives under one browseable
        # session id. Without this each iteration's runs would scatter
        # across separate per-run sessions.
        session_id = observe.start_session(
            workspace=workspace,
            meta={"loop": True, "target_prompt_id": target_prompt_id},
        )
        loop = self.evolution_store.create(
            workspace=workspace,
            target_prompt_id=target_prompt_id,
            orchestrator_agent_id=orchestrator_agent_id,
            solver_agent_id=solver_agent_id,
            iteration_budget=iteration_budget,
            cost_budget_usd=cost_budget_usd,
            score_target=score_target,
            session_id=session_id,
        )

        await self._publish(
            workspace,
            {
                "type": "loop_started",
                "loop_id": loop.id,
                "target_prompt_id": target_prompt_id,
                "iteration_budget": iteration_budget,
                "cost_budget_usd": cost_budget_usd,
                "score_target": score_target,
            },
        )

        task = asyncio.create_task(self._run_loop(loop), name=f"orchestrator:{loop.id}")
        self._tasks[loop.id] = task
        return loop

    def get(self, *, workspace: str, loop_id: str) -> EvolutionLoop:
        try:
            return self.evolution_store.get(loop_id, workspace=workspace)
        except FileNotFoundError as e:
            raise LoopNotFound(str(e)) from e

    def list(self, *, workspace: str) -> list[EvolutionLoop]:
        return self.evolution_store.list(workspace=workspace)

    def recover_stale_loops(
        self, *, workspaces: list[str], now_ns: int | None = None
    ) -> list[str]:
        """Crash-recovery sweep. Walk every workspace's evolution dir;
        any loop record whose `status="running"` but has no in-process
        task tracking it AND was started more than `_STALE_LOOP_THRESHOLD_NS`
        ago is marked terminal as `failed` with
        `stop_reason="crash_recovery"`.

        Without this, a dashboard crash mid-loop leaves the on-disk
        record at `running` forever — the chrome would show the loop
        in `ui.activeLoops` and the kill switch would render, but
        clicking it would have no effect (no task to cancel).

        Returns the list of loop ids that were reaped. Best-effort:
        any per-workspace failure is logged but doesn't abort the
        sweep."""
        ts = now_ns if now_ns is not None else time.time_ns()
        reaped: list[str] = []
        for ws in workspaces:
            try:
                loops = self.evolution_store.list(workspace=ws)
            except Exception:  # noqa: BLE001
                continue
            for cur in loops:
                if cur.status != "running":
                    continue
                if cur.id in self._tasks:
                    continue
                if cur.started_ns and ts - cur.started_ns < _STALE_LOOP_THRESHOLD_NS:
                    continue
                try:
                    self.evolution_store.mark_terminal(
                        cur.id,
                        workspace=ws,
                        status="failed",
                        stop_reason="crash_recovery",
                        failure_reason="dashboard restart while loop was running",
                    )
                    reaped.append(cur.id)
                except Exception:  # noqa: BLE001
                    continue
        return reaped

    async def cancel(self, *, workspace: str, loop_id: str) -> dict[str, list[str]]:
        """Cancel a single loop. Idempotent."""
        # Step 1: durable terminal state. The on-disk record is the
        # source of truth — even if every other step below fails, the
        # next `_run_loop` budget check sees `status != "running"` and
        # exits.
        try:
            self.evolution_store.mark_terminal(
                loop_id,
                workspace=workspace,
                status="cancelled",
                stop_reason="user",
            )
        except FileNotFoundError as e:
            raise LoopNotFound(str(e)) from e

        # Step 2: terminate sub-runs.
        stopped, orphaned = await self._cancel_runs_with_loop_ids({loop_id})

        # Step 3: cancel the orchestrator task.
        await self._cancel_task(loop_id)

        await self._publish(
            workspace,
            {
                "type": "loop_ended",
                "loop_id": loop_id,
                "status": "cancelled",
                "stop_reason": "user",
                "stopped_runs": stopped,
                "orphaned_runs": orphaned,
            },
        )
        return {"stopped": stopped, "orphaned": orphaned}

    async def stop_all(
        self, *, workspace: str | None = None
    ) -> dict[str, list[str]]:
        """Emergency stop. Workspace-scoped if `workspace` is set, else
        global. Walks the registry, cancels every handle whose
        `meta["loop_id"]` is set, and writes terminal state to every
        running loop. Returns within ~5s wall clock.

        Idempotent: a second call with everything already terminated
        returns empty lists cheaply.
        """

        async def _do() -> dict[str, list[str]]:
            # Snapshot loops first. The mark_terminal calls inside the
            # store grab a per-workspace lock; we serialize them across
            # workspaces sequentially to keep the hot path simple.
            workspaces_to_scan: list[str]
            if workspace is not None:
                workspaces_to_scan = [workspace]
            else:
                # Walk every workspace that has at least one loop file.
                # We pull this from the in-memory `_tasks` dict (loop_id
                # is unique across workspaces, but we don't keep a
                # workspace map; resolve by reading each loop's record).
                # For v0, callers only ever pass a workspace; this branch
                # is for the global emergency button which has no
                # workspace context.
                workspaces_to_scan = sorted(
                    {
                        h.workspace
                        for h in self.registry.snapshot()
                        if h.meta.get("loop_id")
                    }
                )

            loop_ids: set[str] = set()
            terminal_loops: list[tuple[str, str]] = []  # (workspace, loop_id)
            for ws in workspaces_to_scan:
                for cur in self.evolution_store.list(workspace=ws):
                    if cur.status == "running":
                        try:
                            self.evolution_store.mark_terminal(
                                cur.id,
                                workspace=ws,
                                status="cancelled",
                                stop_reason="stop_all",
                            )
                        except FileNotFoundError:
                            continue
                        loop_ids.add(cur.id)
                        terminal_loops.append((ws, cur.id))

            # Also include any loop ids surfaced by the registry but
            # not represented on disk — paranoid, since the disk record
            # is canonical, but we'd rather over-cancel than leak.
            for h in self.registry.snapshot():
                lid = h.meta.get("loop_id")
                if lid:
                    loop_ids.add(str(lid))

            stopped, orphaned = await self._cancel_runs_with_loop_ids(loop_ids)

            # Cancel orchestrator tasks — best-effort, with the outer
            # wait_for keeping us inside the global budget.
            for lid in list(self._tasks.keys()):
                await self._cancel_task(lid)

            # Publish loop_ended for every loop we just terminated.
            # Best-effort: if WS publish fails, the on-disk state is
            # the source of truth.
            for ws, lid in terminal_loops:
                try:
                    await self._publish(
                        ws,
                        {
                            "type": "loop_ended",
                            "loop_id": lid,
                            "status": "cancelled",
                            "stop_reason": "stop_all",
                            "stopped_runs": [
                                rid for rid in stopped if self._run_in_loop(rid, lid)
                            ],
                            "orphaned_runs": [
                                rid for rid in orphaned if self._run_in_loop(rid, lid)
                            ],
                        },
                    )
                except Exception:  # noqa: BLE001
                    pass

            return {"stopped": stopped, "orphaned": orphaned}

        try:
            return await asyncio.wait_for(_do(), timeout=_STOP_ALL_TIMEOUT_S)
        except TimeoutError:
            # Fallback: if we time out, do one more pass with proc.kill()
            # on whatever's still alive. Anything still alive AFTER that
            # gets reported as orphaned.
            return await self._final_kill_pass()

    # ── Private — cancellation helpers ──────────────────────────────

    def _run_in_loop(self, run_id: str, loop_id: str) -> bool:
        h = self.registry.get(run_id)
        if h is None:
            return False
        return h.meta.get("loop_id") == loop_id

    async def _cancel_runs_with_loop_ids(
        self, loop_ids: set[str]
    ) -> tuple[list[str], list[str]]:
        """Cancel every registry handle whose `meta.loop_id` is in
        `loop_ids`. Returns (stopped, orphaned).

        Each handle gets `_PER_HANDLE_CANCEL_TIMEOUT_S` to die
        cooperatively; if it doesn't, `proc.kill()` is sent as the
        fallback and the handle is orphaned (it'll be reaped by the
        finally clause of the run task; we just don't wait).
        """
        if not loop_ids:
            return [], []
        victims = [h for h in self.registry.snapshot() if h.meta.get("loop_id") in loop_ids]
        stopped: list[str] = []
        orphaned: list[str] = []
        # Cancel concurrently — sequential would compound the per-handle
        # timeout into N×2s.
        results = await asyncio.gather(
            *(self._cancel_one_handle(h) for h in victims),
            return_exceptions=True,
        )
        for h, ok in zip(victims, results, strict=False):
            if isinstance(ok, Exception):
                orphaned.append(h.run_id)
            elif ok:
                stopped.append(h.run_id)
            else:
                orphaned.append(h.run_id)
        return stopped, orphaned

    async def _cancel_one_handle(self, h: RunHandle) -> bool:
        """Cancel one handle. Returns True if it died inside the
        timeout, False if we had to fall back to proc.kill()."""
        try:
            await asyncio.wait_for(h.cancel(), timeout=_PER_HANDLE_CANCEL_TIMEOUT_S)
            await self.registry.unregister(h.run_id)
            return True
        except TimeoutError:
            # Cooperative cancel didn't finish — escalate.
            if h.proc is not None:
                try:
                    h.proc.kill()
                except (ProcessLookupError, OSError):
                    pass
            try:
                await self.registry.unregister(h.run_id)
            except Exception:  # noqa: BLE001
                pass
            return False
        except Exception:  # noqa: BLE001
            return False

    async def _cancel_task(self, loop_id: str) -> None:
        """Cooperatively cancel an orchestrator task and clean up the
        registry slot. Bounded by `_PER_HANDLE_CANCEL_TIMEOUT_S`."""
        task = self._tasks.pop(loop_id, None)
        if task is None or task.done():
            return
        task.cancel()
        try:
            await asyncio.wait_for(task, timeout=_PER_HANDLE_CANCEL_TIMEOUT_S)
        except (TimeoutError, asyncio.CancelledError, Exception):  # noqa: BLE001
            # Task is uncooperative or the cancel propagated naturally;
            # either way we've done what we can.
            pass

    async def _final_kill_pass(self) -> dict[str, list[str]]:
        """Last-resort cleanup when stop_all itself times out."""
        stopped: list[str] = []
        orphaned: list[str] = []
        for h in self.registry.snapshot():
            if h.meta.get("loop_id") is None:
                continue
            if h.proc is not None:
                try:
                    h.proc.kill()
                    stopped.append(h.run_id)
                except (ProcessLookupError, OSError):
                    orphaned.append(h.run_id)
            else:
                orphaned.append(h.run_id)
            try:
                await self.registry.unregister(h.run_id)
            except Exception:  # noqa: BLE001
                pass
        return {"stopped": stopped, "orphaned": orphaned}

    # ── Private — the loop body ─────────────────────────────────────

    async def _run_loop(self, loop: EvolutionLoop) -> None:
        """The long-running task that drives one evolution loop.

        Each iteration is a try/except island so a single failure
        increments `consecutive_failures` rather than killing the loop;
        three failures in a row → terminal `failed`. This stops a
        hostile orchestrator from burning the entire cost budget on
        iterations that produce nothing useful.
        """
        try:
            for iteration_index in range(loop.iteration_budget):
                # Step 0: pre-flight gate — ALWAYS first. Reads disk,
                # not memory, so a `cancel` write from another caller
                # is honored even if our task hasn't been cancelled
                # yet.
                cur = self.evolution_store.get(loop.id, workspace=loop.workspace)
                if cur.status != "running":
                    return  # cancelled / stop_all set the status
                if cur.cost_used_usd >= cur.cost_budget_usd:
                    self._mark_and_publish_end(
                        cur, status="budget_exhausted", stop_reason="budget_exhausted"
                    )
                    return
                if cur.consecutive_failures >= _MAX_CONSECUTIVE_FAILURES:
                    self._mark_and_publish_end(
                        cur,
                        status="failed",
                        stop_reason="consecutive_failures",
                        failure_reason=(
                            f"{_MAX_CONSECUTIVE_FAILURES} consecutive failures — aborting"
                        ),
                    )
                    return

                try:
                    await self._run_one_iteration(cur, iteration_index)
                except asyncio.CancelledError:
                    raise
                except Exception as e:  # noqa: BLE001
                    observe.log(
                        "orchestrator.iteration",
                        "failure",
                        {
                            "loop_id": cur.id,
                            "iteration": iteration_index,
                            "error": str(e),
                        },
                    )
                    self.evolution_store.bump_failures(cur.id, workspace=cur.workspace)

                # Score-target check after each iteration. Read fresh
                # because update_iteration may have moved the score.
                refreshed = self.evolution_store.get(loop.id, workspace=loop.workspace)
                if refreshed.status != "running":
                    return
                if refreshed.score_target is not None:
                    last = refreshed.iterations[-1] if refreshed.iterations else None
                    if last and last.score is not None and last.score >= refreshed.score_target:
                        self._mark_and_publish_end(
                            refreshed, status="done", stop_reason="score_target"
                        )
                        return

            # Iteration budget exhausted — natural completion.
            final = self.evolution_store.get(loop.id, workspace=loop.workspace)
            if final.status == "running":
                self._mark_and_publish_end(
                    final, status="done", stop_reason="iteration_budget"
                )
        except asyncio.CancelledError:
            # External cancel — terminal status was already written by
            # the canceller; we just exit.
            return
        except Exception as e:  # noqa: BLE001
            # Catastrophic failure inside the loop scaffolding (not the
            # orchestrator call). Mark failed and exit cleanly.
            try:
                cur = self.evolution_store.get(loop.id, workspace=loop.workspace)
                if cur.status == "running":
                    self._mark_and_publish_end(
                        cur,
                        status="failed",
                        stop_reason="orchestrator_error",
                        failure_reason=f"{type(e).__name__}: {e}",
                    )
            except Exception:  # noqa: BLE001
                pass
        finally:
            self._tasks.pop(loop.id, None)

    async def _run_one_iteration(
        self, cur: EvolutionLoop, iteration_index: int
    ) -> None:
        """One iteration's body. Raises on failure (caller catches and
        increments the failure counter)."""
        # Read the target prompt fresh — orchestrator may want to see
        # the current head body, which is what the previous iteration
        # last appended (if any).
        prompt = self.prompt_store.get(cur.target_prompt_id, workspace=cur.workspace)
        head = prompt.head

        # Mint a Run for the orchestrator's LLM call BEFORE invoking the
        # callable. The `Run` writes a JSONL file the dashboard's
        # existing `summarize_run` + RunInspector machinery picks up for
        # free — making the orchestrator's reasoning visible in the
        # same surface as solver runs. Production callable writes a
        # `model_response` event into it; test fakes may ignore.
        # Falls back to None on failure (disk full, perms) so the
        # iteration still runs and the failure surfaces via the normal
        # path.
        # Stamp the orchestrator's run with the coach prompt id (the
        # agent's `prompt_id`) so the coach prompt's row aggregates
        # show its activity. Pre-fix: orchestrator runs were logged
        # with `prompt_id: null`, so the coaches page reported "0 runs"
        # and the iterations tab said "No loops have run on this prompt
        # yet" — both lying about a coach that had driven N iterations.
        # Falls back to None on any agent fetch failure so the
        # iteration still runs even if the agent is gone (the failure
        # is benign for loop progress; just means the coach rollup
        # won't include this run).
        coach_prompt_id_for_meta: str | None = None
        try:
            from observe.agents import AgentStore

            agent = AgentStore().get(
                cur.orchestrator_agent_id, workspace=cur.workspace
            )
            coach_prompt_id_for_meta = agent.prompt_id
        except Exception:  # noqa: BLE001
            coach_prompt_id_for_meta = None

        try:
            orch_run: observe.Run | None = observe.start_run(
                workspace=cur.workspace,
                session_id=cur.session_id or None,
                meta={
                    "loop_id": cur.id,
                    "iteration_index": iteration_index,
                    "kind": "orchestrator",
                    "agent_id": cur.orchestrator_agent_id,
                    # Coach prompt id — the prompt that drove this
                    # orchestrator iteration. Mirrors how solver runs
                    # set `prompt_id` to the target prompt id; the
                    # contract is "every run's prompt_id is the prompt
                    # that drove it."
                    "prompt_id": coach_prompt_id_for_meta,
                },
            )
        except Exception:  # noqa: BLE001
            orch_run = None

        # Plan: orchestrator LLM call. The injected callable handles
        # the actual provider invocation; the service body is provider-
        # agnostic.
        try:
            plan = await self._orchestrator(
                loop=cur,
                target_prompt_body=head.body,
                history=list(cur.iterations),
                run=orch_run,
            )
        except Exception:
            # End the orchestrator run as errored so the inspector
            # shows it terminated with a failure rather than hanging
            # forever as `active`.
            if orch_run is not None:
                try:
                    orch_run.end(status="error")
                except Exception:  # noqa: BLE001
                    pass
            raise

        # Close the orchestrator's run with success — the response was
        # written by the callable; we just record the terminal event.
        if orch_run is not None:
            try:
                orch_run.end(status="text_only")
            except Exception:  # noqa: BLE001
                pass

        # Pre-flight cost-budget check on the orchestrator's own spend.
        # If THIS call already pushed us over budget, we stop before
        # paying for a solver run. Append a BLANK iteration first then
        # call update_iteration to roll the cost in — append doesn't
        # touch loop totals; only update_iteration does.
        if cur.cost_used_usd + plan.cost_usd >= cur.cost_budget_usd:
            it = Iteration(
                index=iteration_index,
                version_id="",  # no version written
                run_id=None,
                orchestrator_run_id=orch_run.run_id if orch_run else None,
                started_ns=time.time_ns(),
                ended_ns=time.time_ns(),
            )
            self.evolution_store.append_iteration(cur.id, it, workspace=cur.workspace)
            self.evolution_store.update_iteration(
                cur.id,
                iteration_index,
                workspace=cur.workspace,
                orchestrator_cost_usd=plan.cost_usd,
                tokens_in=plan.tokens_in,
                tokens_out=plan.tokens_out,
            )
            after = self.evolution_store.get(cur.id, workspace=cur.workspace)
            self._mark_and_publish_end(
                after, status="budget_exhausted", stop_reason="budget_exhausted"
            )
            return

        # No-progress detection — if the orchestrator returns the same
        # body, raise to bump the failure counter. Don't append a
        # version (that would just be a duplicate idempotent write).
        if plan.body.strip() == head.body.strip():
            raise RuntimeError("orchestrator returned identical body — no progress")

        # Write the new version. PromptStore.put auto-appends with
        # parent_version_id pointing to the prior head.
        new_prompt = self.prompt_store.put(
            type(prompt)(
                id=prompt.id,
                name=prompt.name,
                head_version_id=prompt.head_version_id,
                versions=[
                    type(head)(
                        id="",
                        name=prompt.name,
                        body=plan.body,
                        variables=list(head.variables),
                        version=head.version + 1,
                        parent_version_id=head.id,
                        created_ns=0,
                    )
                ],
            ),
            workspace=cur.workspace,
        )
        new_head_id = new_prompt.head_version_id

        # Append a BLANK iteration row before launching the run. The
        # cost / tokens are rolled in via update_iteration below — see
        # the long-form note in EvolutionStore.update_iteration: the
        # delta math requires `old` to be empty for the first roll-up.
        iteration_row = Iteration(
            index=iteration_index,
            version_id=new_head_id,
            run_id=None,
            orchestrator_run_id=orch_run.run_id if orch_run else None,
            started_ns=time.time_ns(),
        )
        self.evolution_store.append_iteration(
            cur.id, iteration_row, workspace=cur.workspace
        )

        # Roll the orchestrator call's cost into the loop totals.
        self.evolution_store.update_iteration(
            cur.id,
            iteration_index,
            workspace=cur.workspace,
            orchestrator_cost_usd=plan.cost_usd,
            tokens_in=plan.tokens_in,
            tokens_out=plan.tokens_out,
        )

        # Re-check the cost budget AFTER the orchestrator's spend has
        # been recorded. This catches the case where the call's actual
        # cost exceeded our pre-flight estimate (rare but possible if
        # the callable lies about cost_usd).
        after_orch = self.evolution_store.get(cur.id, workspace=cur.workspace)
        if after_orch.cost_used_usd >= after_orch.cost_budget_usd:
            self._mark_and_publish_end(
                after_orch,
                status="budget_exhausted",
                stop_reason="budget_exhausted",
            )
            return

        # Launch the solver sub-run. We pass `self._publish` (which
        # swallows broker errors) as the publish callback, NOT
        # `self.realtime.publish_workspace` directly — a broken WS
        # broker must not surface as an iteration failure that burns
        # through the consecutive-failures budget.
        spec = LaunchSpec(
            workspace=cur.workspace,
            agent_id=cur.solver_agent_id,
            prompt_id=cur.target_prompt_id,
            prompt_version_id=new_head_id,
            loop_id=cur.id,
            iteration_index=iteration_index,
        )
        handles = await self._launch_fn(
            spec, registry=self.registry, publish=self._publish
        )
        if not handles:
            raise RuntimeError("control.launch returned no handles")
        run_id = handles[0]["run_id"]
        session_id = handles[0]["session_id"]

        self.evolution_store.update_iteration(
            cur.id,
            iteration_index,
            workspace=cur.workspace,
            run_id=run_id,
        )

        await self._publish(
            cur.workspace,
            {
                "type": "loop_iteration_started",
                "loop_id": cur.id,
                "iteration": iteration_index,
                # `run_id` kept for back-compat — frontend should prefer
                # `solver_run_id`. New `orchestrator_run_id` lets the
                # inspector deep-link to the orchestrator's reasoning.
                "run_id": run_id,
                "solver_run_id": run_id,
                "orchestrator_run_id": orch_run.run_id if orch_run else None,
                "version_id": new_head_id,
                "cost_used_usd": after_orch.cost_used_usd,
                "cost_budget_usd": after_orch.cost_budget_usd,
            },
        )

        # Await the sub-run's terminal state. Re-checks loop status
        # every poll so a `cancel` mid-flight bails out promptly.
        summary = await self._await_run_terminal(
            workspace=cur.workspace,
            session_id=session_id,
            run_id=run_id,
            loop_id=cur.id,
        )
        if summary is None:
            # Loop was cancelled while we were waiting.
            return

        # Score & roll up.
        is_solved = bool(summary.get("is_solved"))
        sub_cost = float(summary.get("cost_usd") or 0.0)
        turns = int(summary.get("turns") or 0)
        sub_tokens_in = int(summary.get("tokens_in") or 0)
        sub_tokens_out = int(summary.get("tokens_out") or 0)
        score = (1.0 if is_solved else 0.0) * (1.0 / (1.0 + sub_cost))

        existing_it = next(
            (it for it in after_orch.iterations if it.index == iteration_index),
            None,
        )
        new_tin = (existing_it.tokens_in or 0) + sub_tokens_in if existing_it else sub_tokens_in
        new_tout = (existing_it.tokens_out or 0) + sub_tokens_out if existing_it else sub_tokens_out

        self.evolution_store.update_iteration(
            cur.id,
            iteration_index,
            workspace=cur.workspace,
            score=score,
            is_solved=is_solved,
            cost_usd=sub_cost,
            turns=turns,
            tokens_in=new_tin,
            tokens_out=new_tout,
            ended_ns=time.time_ns(),
        )
        self.evolution_store.reset_failures(cur.id, workspace=cur.workspace)

        after_iter = self.evolution_store.get(cur.id, workspace=cur.workspace)
        await self._publish(
            cur.workspace,
            {
                "type": "loop_iteration_completed",
                "loop_id": cur.id,
                "iteration": iteration_index,
                "run_id": run_id,
                "solver_run_id": run_id,
                "orchestrator_run_id": orch_run.run_id if orch_run else None,
                "score": score,
                "is_solved": is_solved,
                "cost_used_usd": after_iter.cost_used_usd,
                "cost_budget_usd": after_iter.cost_budget_usd,
                "tokens_in_total": after_iter.tokens_in_total,
                "tokens_out_total": after_iter.tokens_out_total,
            },
        )
        await self._publish(
            cur.workspace,
            {
                "type": "loop_spend_updated",
                "loop_id": cur.id,
                "cost_used_usd": after_iter.cost_used_usd,
                "cost_budget_usd": after_iter.cost_budget_usd,
                "tokens_in_total": after_iter.tokens_in_total,
                "tokens_out_total": after_iter.tokens_out_total,
            },
        )

    async def _await_run_terminal(
        self,
        *,
        workspace: str,
        session_id: str,
        run_id: str,
        loop_id: str,
    ) -> dict[str, Any] | None:
        """Poll `summarize_run` until the run hits terminal status, OR
        the loop is cancelled. Returns the summary dict on success,
        `None` if the loop was cancelled mid-poll."""
        while True:
            cur = self.evolution_store.get(loop_id, workspace=workspace)
            if cur.status != "running":
                return None
            try:
                summary = self._summarize_fn(workspace, session_id, run_id)
                if summary.get("status") and summary["status"] != "active":
                    return summary
            except FileNotFoundError:
                # Run hasn't written its first event yet — keep polling.
                pass
            await asyncio.sleep(_RUN_POLL_INTERVAL_S)

    # ── Private — publishing / terminal helpers ─────────────────────

    def _mark_and_publish_end(
        self,
        loop: EvolutionLoop,
        *,
        status: LoopStatus,
        stop_reason: StopReason,
        failure_reason: str | None = None,
    ) -> None:
        """Mark a loop terminal and publish the loop_ended event in
        one shot. Best-effort on the publish — the on-disk record is
        what matters."""
        try:
            self.evolution_store.mark_terminal(
                loop.id,
                workspace=loop.workspace,
                status=status,
                stop_reason=stop_reason,
                failure_reason=failure_reason,
            )
        except FileNotFoundError:
            return
        # Fire-and-forget the publish — the orchestrator task is sync
        # at this point so we have to schedule.
        asyncio.create_task(
            self._publish(
                loop.workspace,
                {
                    "type": "loop_ended",
                    "loop_id": loop.id,
                    "status": status,
                    "stop_reason": stop_reason,
                    "failure_reason": failure_reason,
                    "cost_used_usd": loop.cost_used_usd,
                    "tokens_in_total": loop.tokens_in_total,
                    "tokens_out_total": loop.tokens_out_total,
                },
            )
        )

    async def _publish(self, workspace: str, msg: dict[str, Any]) -> None:
        try:
            await self.realtime.publish_workspace(workspace, msg)
        except Exception:  # noqa: BLE001
            # Realtime is best-effort. The on-disk loop record is the
            # source of truth for any caller that needs to know what
            # happened.
            pass


DEFAULT_COACH_PROMPT_BODY = """You are a prompt-iteration coach. Your job
is to read the current head version of a target prompt, look at how the
previous iterations performed (cost, solved/not, score), and emit a
revised prompt body that is more likely to score well.

Output ONLY the new prompt body. No preamble, no commentary, no
markdown fences. The text you return becomes the next prompt version
verbatim. Do not echo the previous body unchanged."""

# Back-compat alias for tests + earlier callers. The constant was named
# `_ORCHESTRATOR_SYSTEM_PROMPT` until it became a shared surface (the
# CoachPromptView's "+ new coach prompt" template + this service's
# fallback when an orchestrator agent has no linked prompt). Renaming
# here without breaking imports below.
_ORCHESTRATOR_SYSTEM_PROMPT = DEFAULT_COACH_PROMPT_BODY


def _format_history(history: list[Iteration]) -> str:
    if not history:
        return "(no previous iterations)"
    lines = []
    for it in history[-5:]:  # last 5 iterations to keep the prompt bounded
        bits = [f"iter {it.index}:"]
        if it.is_solved is not None:
            bits.append(f"solved={it.is_solved}")
        if it.cost_usd is not None:
            bits.append(f"cost=${it.cost_usd:.4f}")
        if it.score is not None:
            bits.append(f"score={it.score:.3f}")
        if it.turns is not None:
            bits.append(f"turns={it.turns}")
        lines.append(" ".join(bits))
    return "\n".join(lines)


def _make_real_orchestrator_callable() -> OrchestratorCallable:
    """Production orchestrator-callable.

    Looks up the orchestrator agent on each call so a single service
    instance can drive loops with different orchestrator agents. Makes
    a no-tools LLM call (just `system + user → text`) and computes
    cost from the model's per-million-token rates in
    `harness.budget.PRICING`.

    For now only the `openai` provider is wired here — `claude_code`
    is a CLI-driven path with no tool-less query API. A loop whose
    orchestrator agent uses `claude_code` will fail at the first
    iteration with a clear ProviderNotSupported error rather than
    silently doing nothing.
    """
    # Imports inside the factory so test-only injection paths don't
    # have to drag harness/observe in.
    from harness.budget import PRICING
    from observe.agents import AgentStore
    from observe.prompts import PromptStore

    async def _call(
        *,
        loop: EvolutionLoop,
        target_prompt_body: str,
        history: list[Iteration],
        run: observe.Run | None = None,
    ) -> OrchestratorPlan:
        agent = AgentStore().get(
            loop.orchestrator_agent_id, workspace=loop.workspace
        )
        if agent.provider != "openai":
            raise NotImplementedError(
                f"orchestrator provider {agent.provider!r} not yet supported "
                "(v0 wires openai only — see _make_real_orchestrator_callable)"
            )
        if not agent.model:
            raise ValueError("orchestrator agent must have a model set")

        # Resolve the coach system prompt. Agents linked to a prompt
        # via `agent.prompt_id` use that prompt's head body — letting
        # users author / version coaching styles in PromptsView the
        # same way they author solver prompts. Empty linkage or any
        # fetch failure falls back to the hardcoded default and logs
        # a `coach_prompt_fallback` event into the orchestrator run
        # so the inspector can show why the override didn't apply.
        # Re-fetched per iteration so a mid-loop edit takes effect on
        # the next call without restarting the loop.
        system = _ORCHESTRATOR_SYSTEM_PROMPT
        coach_prompt_id: str | None = None
        if agent.prompt_id:
            try:
                p = PromptStore().get(agent.prompt_id, workspace=loop.workspace)
                body = p.head.body
            except Exception as e:  # noqa: BLE001
                if run is not None:
                    try:
                        run.log(
                            "coach_prompt_fallback",
                            reason="linked_prompt_error",
                            prompt_id=agent.prompt_id,
                            error=str(e),
                        )
                    except Exception:  # noqa: BLE001
                        pass
            else:
                if body.strip():
                    system = body
                    coach_prompt_id = agent.prompt_id
                elif run is not None:
                    try:
                        run.log(
                            "coach_prompt_fallback",
                            reason="linked_prompt_empty",
                            prompt_id=agent.prompt_id,
                        )
                    except Exception:  # noqa: BLE001
                        pass

        # Expand `${include:...}` markers against `docs/rubiks/` before
        # sending the prompt to the model. Applies to the linked-coach
        # body and to the default fallback alike, so a future edit to
        # the default body that uses includes also resolves correctly.
        # See `observe.cube_docs.expand()`.
        system = observe.cube_docs.expand(system)

        from harness.providers.openai import OpenAIProvider

        provider = OpenAIProvider(model=agent.model)
        user = (
            "Current prompt body:\n"
            "---\n"
            f"{target_prompt_body}\n"
            "---\n\n"
            f"Previous iterations:\n{_format_history(history)}\n\n"
            "Emit the revised prompt body."
        )
        # Record the prompt that goes in so the inspector can render
        # *what we asked* alongside *what came back*. Best-effort —
        # JSONL write failures must not fail the iteration. Includes
        # `coach_prompt_id` (or null when default) so the inspector
        # can surface which coaching prompt was actually used.
        if run is not None:
            try:
                run.log(
                    "model_request",
                    system=system,
                    user=user,
                    model=agent.model,
                    provider=agent.provider,
                    coach_prompt_id=coach_prompt_id,
                )
            except Exception:  # noqa: BLE001
                pass
        resp = await provider.query(
            system=system,
            messages=[{"role": "user", "content": user}],
            tools=[],
        )

        in_rate, out_rate = PRICING.get(agent.model, (0.0, 0.0))
        cost = (
            resp.in_tokens * in_rate + resp.out_tokens * out_rate
        ) / 1_000_000.0

        if run is not None:
            try:
                run.log(
                    "model_response",
                    text=resp.text or "",
                    # Forward streaming-replay chunks if the provider
                    # supplied them. Empty for non-streaming providers.
                    # Mirrors the runner.py contract — the EventInspector
                    # reads either field.
                    text_chunks=list(resp.text_chunks),
                    in_tokens=resp.in_tokens,
                    out_tokens=resp.out_tokens,
                    cost_delta_usd=cost,
                    turn=1,
                )
            except Exception:  # noqa: BLE001
                pass

        # 50KB hard cap on the response per the observability spec —
        # a runaway response is treated as a failure rather than
        # spilling into a new PromptVersion.
        if resp.text and len(resp.text) > 50 * 1024:
            raise RuntimeError(
                f"orchestrator response too large: {len(resp.text)} bytes "
                "(max 50KB)"
            )

        body = (resp.text or "").strip()
        if not body:
            raise RuntimeError("orchestrator returned empty body")

        return OrchestratorPlan(
            body=body,
            cost_usd=cost,
            tokens_in=resp.in_tokens,
            tokens_out=resp.out_tokens,
        )

    return _call


__all__ = [
    "LoopAlreadyExists",
    "LoopNotFound",
    "OrchestratorCallable",
    "OrchestratorPlan",
    "OrchestratorService",
    "_make_real_orchestrator_callable",
]
