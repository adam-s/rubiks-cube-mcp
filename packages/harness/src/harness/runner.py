"""The agent loop.

Drives a Provider against an MCP server using Anthropic-shaped tool-use
messages. Cube tools are pure transformers; the harness owns cube state
identity (`current_facelet`) and observability (writes to an `observe.Run`).

Per turn: log `model_turn_start` -> ask provider -> log `model_response` ->
for each tool call inject the current facelet, invoke MCP, log `tool_call`,
update tracked state.
"""

from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass, field
from typing import Any

import observe

from harness.budget import PRICING, Budget, BudgetExceeded
from harness.providers import Provider
from harness.tools import MCPSession

SYSTEM_PROMPT = (
    "You are an agent with access to Rubik's cube tools via MCP. "
    "Cube state is a 54-char Kociemba URFDLB facelet string; moves use "
    "Singmaster notation (U U' U2, R R' R2, etc.). Tools are pure: scramble "
    "returns a scrambled facelet; apply_moves transforms a facelet; "
    "solve_hint returns a solver sequence. "
    "Do NOT call solve_hint — you must reason about the cube and choose "
    "moves yourself; pasting the optimal solver output is forbidden. "
    "Stop emitting tool calls when you believe the cube is solved or you "
    "wish to give up."
)

DEFAULT_PROMPT = "Scramble the cube, then solve it."


def _expand_doc_includes(text: str) -> str:
    """Expand `${include:...}` markers in a prompt fragment.

    Late import keeps a runner started without a docs tree from failing
    at module-load. The expand call is a no-op for any string without
    markers, so wrapping the constants is free.
    """
    if "${include:" not in text:
        return text
    return observe.cube_docs.expand(text)

SOLVED_FACELET = "U" * 9 + "R" * 9 + "F" * 9 + "D" * 9 + "L" * 9 + "B" * 9

# Tools whose first state argument is the current facelet — runner injects it.
_FACELET_TOOLS = frozenset({"apply_moves", "solve_hint"})


@dataclass
class RunConfig:
    provider: Provider | None = (
        None  # Required for in-process runner; None for CLI-driven paths (claude_code).
    )
    prompt: str = DEFAULT_PROMPT
    max_turns: int = 20
    workspace: str = "default"
    session_id: str | None = None
    run_id: str | None = None
    run_meta: dict[str, Any] = field(default_factory=dict)
    pricing_key: str | None = None
    # Optional control-plane provenance. All nullable; absent = "ad-hoc run".
    prompt_id: str | None = None
    prompt_version_id: str | None = None
    agent_id: str | None = None
    parent_run_id: str | None = None
    sweep_id: str | None = None
    loop_id: str | None = None
    iteration_index: int | None = None


def _provenance_meta(cfg: RunConfig) -> dict[str, Any]:
    extra: dict[str, Any] = {}
    for k in (
        "prompt_id",
        "prompt_version_id",
        "agent_id",
        "parent_run_id",
        "sweep_id",
        "loop_id",
        "iteration_index",
    ):
        v = getattr(cfg, k, None)
        if v is not None:
            extra[k] = v
    return extra


@dataclass
class RunResult:
    run_id: str | None
    status: str  # "solved" | "cheated" | "abandoned" | "max_turns" | "budget_exceeded" | "error" | "timeout" | "cancelled"
    turns: int
    final_facelet: str
    is_solved: bool
    spent_usd: float = 0.0
    error: str | None = None
    messages: list[dict[str, Any]] = field(default_factory=list)


def _tool_use_block(call: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "tool_use",
        "id": call["id"],
        "name": call["name"],
        "input": call.get("args", {}),
    }


def _tool_result_block(call_id: str, result: Any) -> dict[str, Any]:
    try:
        content = json.dumps(result, separators=(",", ":"))
    except (TypeError, ValueError):
        content = str(result)
    return {"type": "tool_result", "tool_use_id": call_id, "content": content}


class Runner:
    def __init__(self, budget: Budget):
        self.budget = budget

    async def run(self, cfg: RunConfig, session: MCPSession) -> RunResult:
        if cfg.provider is None:
            raise ValueError("RunConfig.provider is required for in-process Runner.run()")
        provider = cfg.provider
        # Expand `${include:...}` markers against `docs/rubiks/` once at
        # run start. The user prompt body comes from `_resolve_prompt`
        # in dashboard.control which already expands; covering it here
        # too is cheap and makes harness-direct callers (tests, CLI)
        # behave the same.
        system_prompt = _expand_doc_includes(SYSTEM_PROMPT)
        user_prompt = _expand_doc_includes(cfg.prompt)
        messages: list[dict[str, Any]] = [{"role": "user", "content": user_prompt}]
        in_rate, out_rate = (0.0, 0.0)
        if cfg.pricing_key is not None:
            in_rate, out_rate = PRICING[cfg.pricing_key]

        meta = {**cfg.run_meta, **_provenance_meta(cfg)}
        run = observe.start_run(
            workspace=cfg.workspace,
            session_id=cfg.session_id,
            meta=meta,
            run_id=cfg.run_id,
        )
        facelet = SOLVED_FACELET
        # True only after a successful tool call has moved the cube away from
        # SOLVED at some point during this run. Distinguishes "agent solved a
        # scrambled cube" from "agent emitted no real work; cube was solved
        # the whole time" (which we treat as abandoned, not solved).
        was_scrambled = False
        used_hint = False  # True if the model called solve_hint at any point.
        status = "max_turns"
        error: str | None = None
        turns = 0

        cancelled = False
        try:
            for turn in range(cfg.max_turns):
                turns = turn + 1
                run.log("model_turn_start", turn=turns)

                t0 = time.perf_counter_ns()
                try:
                    resp = await provider.query(system_prompt, messages, session.tools)
                except Exception as e:
                    status = "error"
                    error = f"provider error: {e}"
                    break
                latency_ms = (time.perf_counter_ns() - t0) // 1_000_000
                cost_delta = (resp.in_tokens * in_rate + resp.out_tokens * out_rate) / 1e6

                try:
                    self.budget.charge(resp.in_tokens, resp.out_tokens, in_rate, out_rate)
                except BudgetExceeded as e:
                    status = "budget_exceeded"
                    error = str(e)
                    break

                run.log(
                    "model_response",
                    turn=turns,
                    text=resp.text or "",
                    # Streaming-replay chunks. Empty list when the
                    # provider didn't stream (or chose not to surface
                    # chunks); concatenated, this equals `text`. The
                    # EventInspector reads either field — `text` for
                    # a static post-run view, `text_chunks` for the
                    # "watch the response build" replay.
                    text_chunks=list(resp.text_chunks),
                    thinking=resp.thinking,
                    stop_reason=resp.stop_reason,
                    in_tokens=resp.in_tokens,
                    out_tokens=resp.out_tokens,
                    cost_delta_usd=cost_delta,
                    tool_call_count=len(resp.tool_calls),
                    latency_ms=latency_ms,
                )

                blocks: list[dict[str, Any]] = []
                if resp.text:
                    blocks.append({"type": "text", "text": resp.text})
                blocks.extend(_tool_use_block(c) for c in resp.tool_calls)
                messages.append({"role": "assistant", "content": blocks})

                if not resp.tool_calls:
                    if was_scrambled and facelet == SOLVED_FACELET:
                        status = "cheated" if used_hint else "solved"
                    else:
                        status = "abandoned"
                    break

                tool_results: list[dict[str, Any]] = []
                for call in resp.tool_calls:
                    name = call["name"]
                    args = dict(call.get("args") or {})
                    if name in _FACELET_TOOLS:
                        args["facelet"] = facelet
                    if name == "solve_hint":
                        used_hint = True
                    t = time.perf_counter_ns()
                    try:
                        result = await session.call(name, args)
                    except Exception as e:
                        result = {"error": f"{type(e).__name__}: {e}"}
                    ok = isinstance(result, dict) and "error" not in result
                    if ok and "facelet" in result:
                        facelet = result["facelet"]
                        if facelet != SOLVED_FACELET:
                            was_scrambled = True
                    run.log(
                        "tool_call",
                        tool=name,
                        args=args,
                        result_state=facelet,
                        result=result,
                        latency_ms=(time.perf_counter_ns() - t) // 1_000_000,
                        ok=ok,
                    )
                    tool_results.append(_tool_result_block(call["id"], result))
                messages.append({"role": "user", "content": tool_results})

                if was_scrambled and facelet == SOLVED_FACELET:
                    status = "cheated" if used_hint else "solved"
                    break
        except asyncio.CancelledError:
            cancelled = True
            status = "cancelled"
            raise
        finally:
            if cancelled:
                status = "cancelled"
            is_solved = (
                was_scrambled and facelet == SOLVED_FACELET and not used_hint and not cancelled
            )
            run.end(status=status, final_facelet=facelet, is_solved=is_solved)

        return RunResult(
            run_id=run.run_id,
            status=status,
            turns=turns,
            final_facelet=facelet,
            is_solved=is_solved,
            spent_usd=self.budget.spent_usd,
            error=error,
            messages=messages,
        )
