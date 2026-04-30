"""Evolution loops — orchestrator-driven prompt iteration.

One JSON file per loop id under `<workspace>/evolution/<id>.json`. The
file holds the loop's static config (target, agents, budgets) and the
rolling list of `Iteration` records, each one capturing a (version,
sub-run, score) triple. The loop's terminal status (`done`,
`cancelled`, `budget_exhausted`, `failed`) is the on-disk signal of
record — services check the file before each iteration so a crash
mid-loop cannot auto-resume spending.

Cost-budget enforcement is the single non-negotiable invariant of this
module: every read returns `cost_used_usd` so callers can refuse the
next iteration when it crosses `cost_budget_usd`. The store does not
itself enforce — it provides truthful storage; enforcement lives in
the orchestrator service that owns the loop's task.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any, Literal

from observe._io import atomic_write_json, from_doc, new_id
from observe.locks import workspace_write_lock
from observe.paths import workspace_dir

# ── Status vocabulary ─────────────────────────────────────────────────────────
# Five terminal states, one running. `budget_exhausted` is its own status
# (not folded into `done`) so the UI can distinguish "we hit the goal"
# from "we ran out of money before doing so."
LoopStatus = Literal[
    "running",
    "done",
    "failed",
    "cancelled",
    "budget_exhausted",
]

StopReason = Literal[
    "user",
    "stop_all",
    "budget_exhausted",
    "iteration_budget",
    "score_target",
    "consecutive_failures",
    "orchestrator_error",
    "crash_recovery",
]


def evolution_dir(workspace: str) -> Path:
    p = workspace_dir(workspace) / "evolution"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _path(workspace: str, loop_id: str) -> Path:
    return evolution_dir(workspace) / f"{loop_id}.json"


@dataclass(frozen=True)
class Iteration:
    """One step of an evolution loop.

    `index` is monotonic from 0. `version_id` is set the moment the
    orchestrator writes the new prompt version; `run_id` is set the
    moment the solver sub-run is launched; `orchestrator_run_id` is
    set the moment the orchestrator's own LLM call mints its Run (a
    separate Run from the solver, so the inspector can show the
    orchestrator's prompt + response). The four cost/score fields
    fill in after the run terminates. A row with `run_id is None`
    represents a partial iteration that crashed before launch — the
    orchestrator service uses that as a signal to refuse to retry the
    same iteration index (avoiding silent double-spend).
    """

    index: int
    version_id: str
    run_id: str | None = None
    orchestrator_run_id: str | None = None
    score: float | None = None
    is_solved: bool | None = None
    cost_usd: float | None = None
    orchestrator_cost_usd: float | None = None
    tokens_in: int | None = None
    tokens_out: int | None = None
    turns: int | None = None
    started_ns: int = 0
    ended_ns: int | None = None


@dataclass(frozen=True)
class EvolutionLoop:
    """Top-level loop record.

    `cost_budget_usd` is required (no default) because we never want to
    silently default to a budget — a missing budget is a programming
    error, not "unlimited." The dataclass uses `field(default=...)` only
    for fields that have a meaningful default; `cost_budget_usd` and
    `iteration_budget` are positional/required.
    """

    id: str
    workspace: str
    target_prompt_id: str
    orchestrator_agent_id: str
    solver_agent_id: str
    iteration_budget: int
    cost_budget_usd: float
    session_id: str = ""
    status: LoopStatus = "running"
    score_target: float | None = None
    cost_used_usd: float = 0.0
    tokens_in_total: int = 0
    tokens_out_total: int = 0
    iterations: list[Iteration] = field(default_factory=list)
    started_ns: int = 0
    stopped_ns: int | None = None
    failure_reason: str | None = None
    stop_reason: StopReason | None = None
    consecutive_failures: int = 0


def _doc_to_loop(doc: dict[str, Any]) -> EvolutionLoop:
    iters = [from_doc(Iteration, it) for it in doc.get("iterations", [])]
    valid_loop_keys = {
        "id",
        "workspace",
        "target_prompt_id",
        "orchestrator_agent_id",
        "solver_agent_id",
        "iteration_budget",
        "cost_budget_usd",
        "session_id",
        "status",
        "score_target",
        "cost_used_usd",
        "tokens_in_total",
        "tokens_out_total",
        "started_ns",
        "stopped_ns",
        "failure_reason",
        "stop_reason",
        "consecutive_failures",
    }
    payload = {k: v for k, v in doc.items() if k in valid_loop_keys}
    return EvolutionLoop(iterations=iters, **payload)


def _loop_to_doc(loop: EvolutionLoop) -> dict[str, Any]:
    doc = asdict(loop)
    return doc


class EvolutionStore:
    """File-per-loop storage with workspace-scoped write locking.

    Read APIs (`get`, `list`) take the lock briefly; write APIs (`put`,
    `append_iteration`, `update_iteration`, `mark_terminal`) hold it
    across read-modify-write so concurrent appends never lose data.
    """

    def list(self, *, workspace: str) -> list[EvolutionLoop]:
        d = evolution_dir(workspace)
        out: list[EvolutionLoop] = []
        for p in sorted(d.glob("*.json")):
            try:
                doc = json.loads(p.read_text("utf-8"))
                out.append(_doc_to_loop(doc))
            except (json.JSONDecodeError, FileNotFoundError):
                # Skip malformed records rather than fail the whole list —
                # a partial write or a foreign file in the dir shouldn't
                # blind the user to their other loops.
                continue
        return out

    def get(self, loop_id: str, *, workspace: str) -> EvolutionLoop:
        p = _path(workspace, loop_id)
        if not p.exists():
            raise FileNotFoundError(f"loop not found: {workspace}/{loop_id}")
        return _doc_to_loop(json.loads(p.read_text("utf-8")))

    def exists(self, loop_id: str, *, workspace: str) -> bool:
        return _path(workspace, loop_id).exists()

    def put(self, loop: EvolutionLoop) -> EvolutionLoop:
        """Create or overwrite a loop record. Caller controls the id;
        new loops should pass `id=new_id()` (or use `create`)."""
        with workspace_write_lock(loop.workspace):
            atomic_write_json(_path(loop.workspace, loop.id), _loop_to_doc(loop))
        return loop

    def create(
        self,
        *,
        workspace: str,
        target_prompt_id: str,
        orchestrator_agent_id: str,
        solver_agent_id: str,
        iteration_budget: int,
        cost_budget_usd: float,
        score_target: float | None = None,
        session_id: str = "",
    ) -> EvolutionLoop:
        """Mint a new loop with a fresh id. Validates the budgets — both
        must be strictly positive. A zero/negative cost budget is a
        programming error worth crashing on, not silently coercing.

        `session_id` may be passed by the orchestrator service so every
        artifact a loop produces (orchestrator runs, solver runs) lives
        under one browseable session."""
        if iteration_budget <= 0:
            raise ValueError(f"iteration_budget must be > 0, got {iteration_budget}")
        if cost_budget_usd <= 0:
            raise ValueError(f"cost_budget_usd must be > 0, got {cost_budget_usd}")
        loop = EvolutionLoop(
            id=new_id(),
            workspace=workspace,
            target_prompt_id=target_prompt_id,
            orchestrator_agent_id=orchestrator_agent_id,
            solver_agent_id=solver_agent_id,
            iteration_budget=iteration_budget,
            cost_budget_usd=cost_budget_usd,
            session_id=session_id,
            score_target=score_target,
            status="running",
            started_ns=time.time_ns(),
        )
        return self.put(loop)

    def append_iteration(
        self,
        loop_id: str,
        iteration: Iteration,
        *,
        workspace: str,
    ) -> EvolutionLoop:
        """Append a new iteration row. Refuses if an iteration with the
        same `index` already exists — prevents double-spend on retry
        bugs."""
        with workspace_write_lock(workspace):
            cur = self.get(loop_id, workspace=workspace)
            if any(it.index == iteration.index for it in cur.iterations):
                raise ValueError(
                    f"iteration {iteration.index} already exists in loop {loop_id}"
                )
            new_iters = list(cur.iterations) + [iteration]
            updated = replace(cur, iterations=new_iters)
            atomic_write_json(_path(workspace, loop_id), _loop_to_doc(updated))
            return updated

    def update_iteration(
        self,
        loop_id: str,
        index: int,
        *,
        workspace: str,
        run_id: str | None = None,
        orchestrator_run_id: str | None = None,
        score: float | None = None,
        is_solved: bool | None = None,
        cost_usd: float | None = None,
        orchestrator_cost_usd: float | None = None,
        tokens_in: int | None = None,
        tokens_out: int | None = None,
        turns: int | None = None,
        ended_ns: int | None = None,
    ) -> EvolutionLoop:
        """Patch fields on an existing iteration AND roll up cost/tokens
        into the loop totals. Cost/token totals only update on the
        deltas this call introduces — re-calling with the same values
        does NOT double-count, because we read the existing row and add
        only the difference."""
        with workspace_write_lock(workspace):
            cur = self.get(loop_id, workspace=workspace)
            target_idx = None
            for i, it in enumerate(cur.iterations):
                if it.index == index:
                    target_idx = i
                    break
            if target_idx is None:
                raise ValueError(f"iteration {index} not found in loop {loop_id}")

            old = cur.iterations[target_idx]

            def _resolve(new_val: Any, old_val: Any) -> Any:
                return new_val if new_val is not None else old_val

            new_run = _resolve(run_id, old.run_id)
            new_orch_run = _resolve(orchestrator_run_id, old.orchestrator_run_id)
            new_score = _resolve(score, old.score)
            new_solved = _resolve(is_solved, old.is_solved)
            new_cost = _resolve(cost_usd, old.cost_usd)
            new_orch_cost = _resolve(orchestrator_cost_usd, old.orchestrator_cost_usd)
            new_tin = _resolve(tokens_in, old.tokens_in)
            new_tout = _resolve(tokens_out, old.tokens_out)
            new_turns = _resolve(turns, old.turns)
            new_ended = _resolve(ended_ns, old.ended_ns)

            updated_it = replace(
                old,
                run_id=new_run,
                orchestrator_run_id=new_orch_run,
                score=new_score,
                is_solved=new_solved,
                cost_usd=new_cost,
                orchestrator_cost_usd=new_orch_cost,
                tokens_in=new_tin,
                tokens_out=new_tout,
                turns=new_turns,
                ended_ns=new_ended,
            )

            # Roll up cost/token deltas. Only count the *difference*
            # from the prior values so repeated calls with the same
            # numbers don't inflate the loop totals.
            d_cost = (new_cost or 0.0) - (old.cost_usd or 0.0)
            d_orch_cost = (new_orch_cost or 0.0) - (old.orchestrator_cost_usd or 0.0)
            d_tin = (new_tin or 0) - (old.tokens_in or 0)
            d_tout = (new_tout or 0) - (old.tokens_out or 0)

            new_iters = list(cur.iterations)
            new_iters[target_idx] = updated_it

            updated = replace(
                cur,
                iterations=new_iters,
                cost_used_usd=cur.cost_used_usd + d_cost + d_orch_cost,
                tokens_in_total=cur.tokens_in_total + d_tin,
                tokens_out_total=cur.tokens_out_total + d_tout,
            )
            atomic_write_json(_path(workspace, loop_id), _loop_to_doc(updated))
            return updated

    def mark_terminal(
        self,
        loop_id: str,
        *,
        workspace: str,
        status: LoopStatus,
        stop_reason: StopReason | None,
        failure_reason: str | None = None,
    ) -> EvolutionLoop:
        """Atomically transition a loop to a terminal state. Idempotent
        — calling with the same status on an already-terminal loop is a
        no-op (so `stop_all` racing with a natural `done` doesn't
        explode)."""
        with workspace_write_lock(workspace):
            cur = self.get(loop_id, workspace=workspace)
            if cur.status != "running":
                # Already terminal; preserve the original terminal state
                # rather than overwriting it. This is the load-bearing
                # idempotence: a `stop_all` arriving 10ms after a loop
                # naturally finished must not corrupt the record.
                return cur
            updated = replace(
                cur,
                status=status,
                stopped_ns=time.time_ns(),
                failure_reason=failure_reason,
                stop_reason=stop_reason,
            )
            atomic_write_json(_path(workspace, loop_id), _loop_to_doc(updated))
            return updated

    def bump_failures(self, loop_id: str, *, workspace: str) -> EvolutionLoop:
        """Increment the consecutive-failures counter. Used by the
        service to detect stuck orchestrators."""
        with workspace_write_lock(workspace):
            cur = self.get(loop_id, workspace=workspace)
            updated = replace(cur, consecutive_failures=cur.consecutive_failures + 1)
            atomic_write_json(_path(workspace, loop_id), _loop_to_doc(updated))
            return updated

    def reset_failures(self, loop_id: str, *, workspace: str) -> EvolutionLoop:
        """Zero the failure counter on a successful iteration."""
        with workspace_write_lock(workspace):
            cur = self.get(loop_id, workspace=workspace)
            if cur.consecutive_failures == 0:
                return cur
            updated = replace(cur, consecutive_failures=0)
            atomic_write_json(_path(workspace, loop_id), _loop_to_doc(updated))
            return updated


__all__ = [
    "EvolutionLoop",
    "EvolutionStore",
    "Iteration",
    "LoopStatus",
    "StopReason",
    "evolution_dir",
]
