"""Control plane: launch + register + cancel runs.

Runs come from one of two execution backends:

- In-process: `harness.Runner.run()` (OpenAI / fake providers). One asyncio
  Task per run, tracked in `RunRegistry`. Cancelling cancels the Task; the
  runner records `status="cancelled"` in its `finally:` block.
- Subprocess: `harness.run_claude_code()`. Same Task wrapping, but the
  registry also keeps a handle to the `asyncio.subprocess.Process` so an
  external cancel can `terminate()` it directly.

The launcher resolves Agent + Prompt artifacts (when referenced by id),
expands `axes` into a cartesian sweep, and emits `run_started` /
`run_cancelled` lifecycle messages on the workspace channel of the Hub.
"""

from __future__ import annotations

import asyncio
import itertools
import os
import secrets
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

import observe
from fastapi import HTTPException
from harness import Budget, RunConfig, Runner
from harness.claude_code import run_claude_code
from harness.providers.fake import (
    scenario_flail_then_quit,
    scenario_perfect_solve,
    scenario_use_hint,
)


def assert_launch_allowed() -> None:
    """403 unless `RUBIKS_DASHBOARD_ALLOW_LAUNCH=1`. Default off — the
    dashboard is read-only by default to guard against an unauthenticated
    listener accepting commands."""
    if os.environ.get("RUBIKS_DASHBOARD_ALLOW_LAUNCH") != "1":
        raise HTTPException(
            status_code=403,
            detail="control endpoints disabled; set RUBIKS_DASHBOARD_ALLOW_LAUNCH=1",
        )


@dataclass
class LaunchSpec:
    workspace: str
    agent_id: str | None = None
    provider: str | None = None
    model: str | None = None
    prompt_id: str | None = None
    prompt_version_id: str | None = None
    prompt_text: str | None = None
    tools: list[str] | None = None
    config_override: dict[str, Any] = field(default_factory=dict)
    axes: dict[str, list[Any]] | None = None
    parent_run_id: str | None = None
    max_turns: int | None = None
    wall_seconds: float | None = None
    # Fake-provider scenarios for tests + smoke runs without spending money.
    fake_scenario: str | None = None
    fake_seed: int = 42
    # Evolution-loop attribution. When set, this run is iteration N of
    # an OrchestratorService loop. The fields propagate into RunHandle.meta
    # so `stop_all` can walk the registry and cancel every loop-attached
    # run without needing to know loop ids.
    loop_id: str | None = None
    iteration_index: int | None = None

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> LaunchSpec:
        allowed = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        return cls(**{k: v for k, v in d.items() if k in allowed})


@dataclass
class RunHandle:
    run_id: str
    workspace: str
    session_id: str
    kind: str  # 'openai' | 'claude_code' | 'fake'
    task: asyncio.Task[Any]
    parent_run_id: str | None = None
    sweep_id: str | None = None
    proc: asyncio.subprocess.Process | None = None
    started_ns: int = 0
    meta: dict[str, Any] = field(default_factory=dict)

    async def cancel(self) -> None:
        if self.proc is not None:
            try:
                self.proc.terminate()
            except ProcessLookupError:
                pass
        if not self.task.done():
            self.task.cancel()
            try:
                await self.task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass


class RunRegistry:
    def __init__(self) -> None:
        self._by_id: dict[str, RunHandle] = {}
        self._lock = asyncio.Lock()

    async def register(self, handle: RunHandle) -> None:
        async with self._lock:
            self._by_id[handle.run_id] = handle

    async def unregister(self, run_id: str) -> None:
        async with self._lock:
            self._by_id.pop(run_id, None)

    def get(self, run_id: str) -> RunHandle | None:
        return self._by_id.get(run_id)

    def snapshot(self) -> list[RunHandle]:
        """Return a list of current handles. Safe to iterate without holding
        the registry lock — concurrent unregister cannot mutate this list."""
        # dict() copy is itself a snapshot; in CPython this is atomic for
        # plain dicts, so we don't need the asyncio lock (which sync callers
        # can't take anyway).
        return list(dict(self._by_id).values())

    def active(self) -> list[dict[str, Any]]:
        out = []
        for h in self.snapshot():
            out.append(
                {
                    "run_id": h.run_id,
                    "workspace": h.workspace,
                    "session_id": h.session_id,
                    "kind": h.kind,
                    "started_ns": h.started_ns,
                    "parent_run_id": h.parent_run_id,
                    "sweep_id": h.sweep_id,
                    "meta": h.meta,
                }
            )
        return out

    async def cancel(self, run_id: str) -> bool:
        import observe

        h = self._by_id.get(run_id)
        if h is None:
            observe.log("dashboard.registry.cancel", "miss", {"run_id": run_id})
            return False
        observe.log("dashboard.registry.cancel", "hit", {"run_id": run_id})
        await h.cancel()
        await self.unregister(run_id)
        return True

    async def cancel_workspace(self, workspace: str) -> list[str]:
        """Cancel and unregister every active handle attached to `workspace`.
        Used by the workspace-delete path so a recursive rmtree doesn't
        race a still-live writer recreating files behind it (Run.log
        opens with O_CREAT on every event — the same hazard that
        motivated the run-delete 409 guard, but here we cancel rather
        than refuse). Unregistering immediately is important: the caller
        is about to rmtree the workspace dir, so we don't want an orphan
        registry entry to persist past the workspace's existence.
        Returns the cancelled run ids in cancel-order.
        """
        cancelled_ids: list[str] = []
        async with self._lock:
            victims = [(rid, h) for rid, h in self._by_id.items() if h.workspace == workspace]
        for rid, h in victims:
            await h.cancel()
            await self.unregister(rid)
            cancelled_ids.append(rid)
        return cancelled_ids

    async def cancel_descendants(self, run_id: str) -> list[str]:
        """Cancel any active handles whose parent_run_id chains back to run_id."""
        cancelled_ids: list[str] = []
        frontier = {run_id}
        while frontier:
            # Snapshot under the lock, then await cancels outside it (cancel
            # can take time; holding the lock across awaits would serialize
            # unrelated registry ops and risk deadlock with task `finally:`
            # blocks calling unregister()).
            async with self._lock:
                victims = [
                    (rid, self._by_id[rid])
                    for rid in list(self._by_id)
                    if self._by_id[rid].parent_run_id in frontier
                ]
            next_frontier: set[str] = set()
            for rid, h in victims:
                await h.cancel()
                cancelled_ids.append(rid)
                next_frontier.add(rid)
            frontier = next_frontier
        return cancelled_ids


def _new_id() -> str:
    return f"{int(time.time())}-{secrets.token_hex(8)}"


def _resolve_prompt(spec: LaunchSpec) -> tuple[str, str | None, str | None]:
    """Return (prompt_text, prompt_id, prompt_version_id).

    If the caller named a specific `prompt_version_id` that doesn't exist,
    raise — silently falling back to head would run a different prompt than
    the caller asked for.

    `${include:...}` markers in the prompt body are expanded against
    `docs/rubiks/` before the body is returned, so the agent sees the
    fully-resolved string. Failures in include resolution propagate as
    `IncludeError` — silently dropping a missing include would let an
    agent run with a hollow prompt.
    """
    if spec.prompt_id:
        prompt = observe.prompt_store.get(spec.prompt_id, workspace=spec.workspace)
        if spec.prompt_version_id is None:
            version = prompt.head
        else:
            version = next((v for v in prompt.versions if v.id == spec.prompt_version_id), None)
            if version is None:
                raise ValueError(
                    f"prompt version not found: {spec.prompt_id}/{spec.prompt_version_id}"
                )
        return observe.cube_docs.expand(version.body), prompt.id, version.id
    return (observe.cube_docs.expand(spec.prompt_text or ""), None, None)


def _resolve_agent(spec: LaunchSpec) -> dict[str, Any]:
    """Fold an Agent's defaults under the spec. Spec values override."""
    if not spec.agent_id:
        return {}
    agent = observe.agent_store.get(spec.agent_id, workspace=spec.workspace)
    out: dict[str, Any] = {
        "provider": agent.provider,
        "model": agent.model,
        "tool_set": agent.tool_set,
        "default_config": dict(agent.default_config),
        "prompt_id": agent.prompt_id,
    }
    return out


def _expand_axes(axes: dict[str, list[Any]] | None) -> list[dict[str, Any]]:
    if not axes:
        return [{}]
    keys = list(axes.keys())
    grids = [axes[k] for k in keys]
    for k, g in zip(keys, grids, strict=True):
        if not isinstance(g, list) or len(g) == 0:
            raise HTTPException(status_code=400, detail=f"axes['{k}'] must be a non-empty list")
    return [dict(zip(keys, combo, strict=True)) for combo in itertools.product(*grids)]


# Hard cap on cartesian sweep size. A typo like `seed: list(range(10000))`
# would otherwise fan out into thousands of paid runs / OOM the dashboard.
# Mirror this constant in `web/src/lib/launcher/estimate.ts`.
_MAX_SWEEP_COMBOS = 64

FAKE_SCENARIOS = ("perfect", "hint", "flail")

# `tool_set` is a tag gating which MCP tools the agent is allowed to call.
# Today only the cube tool set exists; reject anything else at the API
# boundary rather than silently ignoring it.
_SUPPORTED_TOOL_SETS = ("cube",)


def _fake_provider_for(scenario: str, seed: int):
    if scenario == "perfect":
        return scenario_perfect_solve(scramble_seed=seed, scramble_length=4)
    if scenario == "hint":
        return scenario_use_hint(scramble_seed=seed, scramble_length=4)
    if scenario == "flail":
        return scenario_flail_then_quit(turns=2, seed=seed)
    raise ValueError(f"unknown fake scenario: {scenario}")


# Cap inline prompt body kept on run_start.meta. Bigger than that and the
# JSONL line gets unwieldy; the user can always fish the original out of
# their POST body if they truly need the full text.
_INLINE_PROMPT_MAX_CHARS = 4096


def _inline_prompt_meta(
    base: dict[str, Any], prompt_text: str, prompt_id: str | None
) -> dict[str, Any]:
    """Stamp `prompt_text` onto run_meta for ad-hoc inline launches.

    Indexed prompts (with prompt_id) are already retrievable via the prompt
    store; we don't duplicate their body. Inline prompts have no other home,
    so without this stamp the actual prompt the user typed would be invisible
    after launch.
    """
    if prompt_id is not None or not prompt_text:
        return base
    truncated = prompt_text[:_INLINE_PROMPT_MAX_CHARS]
    out = dict(base)
    out["prompt_text"] = truncated
    if len(prompt_text) > _INLINE_PROMPT_MAX_CHARS:
        out["prompt_text_truncated"] = True
    return out


async def _run_in_process_fake(
    *,
    spec: LaunchSpec,
    workspace: str,
    session_id: str,
    run_id: str,
    prompt_text: str,
    prompt_id: str | None,
    prompt_version_id: str | None,
    sweep_id: str | None,
    combo: dict[str, Any],
    max_turns: int | None = None,
    budget_usd: float = 1.0,
    seed: int | None = None,
) -> None:
    """In-process Runner.run with the fake provider. Used by tests + sweeps."""
    from harness.tools import MCPSession

    scenario = spec.fake_scenario or "perfect"
    eff_seed = int(seed if seed is not None else combo.get("seed", spec.fake_seed))
    provider = _fake_provider_for(scenario, eff_seed)
    cfg = RunConfig(
        provider=provider,
        prompt=prompt_text or "solve",
        max_turns=int(max_turns if max_turns is not None else (spec.max_turns or 6)),
        workspace=workspace,
        session_id=session_id,
        run_id=run_id,
        prompt_id=prompt_id,
        prompt_version_id=prompt_version_id,
        agent_id=spec.agent_id,
        parent_run_id=spec.parent_run_id,
        sweep_id=sweep_id,
        loop_id=spec.loop_id,
        iteration_index=spec.iteration_index,
        run_meta=_inline_prompt_meta({"provider": "fake", **combo}, prompt_text, prompt_id),
    )
    runner = Runner(budget=Budget(cap_usd=float(budget_usd)))
    async with MCPSession() as session:
        await runner.run(cfg, session)


async def launch(
    spec: LaunchSpec,
    *,
    registry: RunRegistry,
    publish: Callable[[str, dict[str, Any]], Awaitable[None]] | None = None,
) -> list[dict[str, Any]]:
    """Resolve agent/prompt, expand sweep, kick off one tracked task per combo.

    Returns a list of `{run_id, workspace, session_id, sweep_id?}` dicts (one per
    cartesian combo, or one if no axes).
    """
    import observe

    observe.log(
        "dashboard.control.launch",
        "start",
        lambda: {
            "workspace": spec.workspace,
            "agent_id": spec.agent_id,
            "provider": spec.provider,
            "model": spec.model,
            "axes_keys": list((spec.axes or {}).keys()),
        },
    )
    # Resolve workspace defaults first so agent / ad-hoc resolution can fall
    # through to them when caller didn't supply provider/model/tool_set.
    try:
        from observe.workspaces import WorkspaceStore

        _ws_store = WorkspaceStore()
        if _ws_store.exists(spec.workspace):
            ws = _ws_store.get(spec.workspace)
            if spec.provider is None and ws.default_provider:
                spec.provider = ws.default_provider
            if spec.model is None and ws.default_model:
                spec.model = ws.default_model
    except Exception:  # noqa: BLE001
        pass

    agent_resolved = _resolve_agent(spec)
    agent_default_config: dict[str, Any] = {}
    if agent_resolved:
        if spec.provider is None:
            spec.provider = agent_resolved["provider"]
        if spec.model is None:
            spec.model = agent_resolved.get("model")
        if spec.prompt_id is None:
            spec.prompt_id = agent_resolved.get("prompt_id")
        agent_default_config = dict(agent_resolved.get("default_config") or {})
        agent_tool_set = agent_resolved.get("tool_set")
        if agent_tool_set is not None and agent_tool_set not in _SUPPORTED_TOOL_SETS:
            raise HTTPException(
                status_code=400,
                detail=f"unsupported tool_set: {agent_tool_set!r}; supported: {list(_SUPPORTED_TOOL_SETS)}",
            )

    prompt_text, prompt_id, prompt_version_id = _resolve_prompt(spec)

    combos = _expand_axes(spec.axes)
    if len(combos) > _MAX_SWEEP_COMBOS:
        raise HTTPException(
            status_code=400,
            detail=f"sweep too large: {len(combos)} combos exceeds cap of {_MAX_SWEEP_COMBOS}",
        )
    sweep_id = _new_id() if (spec.axes and len(combos) > 1) else None
    provider_name = (spec.provider or "fake").lower()

    out: list[dict[str, Any]] = []
    for combo in combos:
        # Mint a fresh session per launch so sweep entries are siblings
        # under one workspace (the existing CLI session model is per-launch).
        session_id = observe.start_session(
            workspace=spec.workspace,
            meta={"provider": provider_name, "sweep_id": sweep_id, **combo},
        )
        run_id = _new_id()
        # Layered config: agent default → spec.config_override → combo (sweep).
        # Later wins. Used to derive max_turns / wall_seconds / budget_usd / seed.
        merged_cfg: dict[str, Any] = {
            **agent_default_config,
            **(spec.config_override or {}),
            **combo,
        }
        eff_max_turns = int(merged_cfg.get("max_turns", spec.max_turns or 6))
        eff_wall_seconds = float(merged_cfg.get("wall_seconds", spec.wall_seconds or 120.0))
        eff_budget_usd = float(merged_cfg.get("budget_usd", merged_cfg.get("budget", 1.0)))
        eff_seed = int(merged_cfg.get("seed", spec.fake_seed))
        # Apply axes overrides at the spec layer so both providers honor them.
        combo_model = combo.get("model", spec.model)

        # Validate provider-specific requirements SYNCHRONOUSLY, before
        # spawning the async _drive. Earlier this check lived inside
        # `_drive` for the openai branch (line 519 below); by the time
        # _drive runs the launch endpoint has already returned 200 with
        # a run_id, so any validation error is invisible to the caller
        # — the run silently never actually starts. Hoist it here so
        # /runs honestly 400s on bad specs.
        if provider_name == "openai" and not combo_model:
            raise HTTPException(
                status_code=400,
                detail="openai provider requires a model",
            )
        # Same shape as the model check above — fail synchronously if the
        # SDK won't be able to construct a client. Pre-fix `OpenAIProvider()`
        # raised inside the async task, which logged via stdlib only and
        # left POST /runs returning 200 with a run_id that never produced
        # a single event. The wizard then sat on an empty timeline with
        # no clue why.
        if provider_name == "openai" and not os.environ.get("OPENAI_API_KEY"):
            raise HTTPException(
                status_code=400,
                detail=(
                    "OPENAI_API_KEY is not set in the dashboard's environment. "
                    "The dashboard auto-loads `.env` from the repo root on "
                    "startup — add OPENAI_API_KEY=... there and restart, "
                    "or switch the agent to provider=claude_code / fake."
                ),
            )

        if provider_name == "claude_code":
            kind = "claude_code"

            async def _drive(
                *,
                combo=combo,
                run_id=run_id,
                session_id=session_id,
                prompt_text=prompt_text,
                prompt_id=prompt_id,
                prompt_version_id=prompt_version_id,
                sweep_id=sweep_id,
                model=combo_model,
                _spec=spec,
                _max_turns=eff_max_turns,
                _wall_seconds=eff_wall_seconds,
                _on_proc,
            ) -> None:
                cfg = RunConfig(
                    workspace=_spec.workspace,
                    session_id=session_id,
                    run_id=run_id,
                    prompt=prompt_text or "solve the cube",
                    max_turns=_max_turns,
                    prompt_id=prompt_id,
                    prompt_version_id=prompt_version_id,
                    agent_id=_spec.agent_id,
                    parent_run_id=_spec.parent_run_id,
                    sweep_id=sweep_id,
                    loop_id=_spec.loop_id,
                    iteration_index=_spec.iteration_index,
                    run_meta=_inline_prompt_meta(
                        {"provider": "claude_code", "model": model, **combo},
                        prompt_text,
                        prompt_id,
                    ),
                )
                await run_claude_code(
                    cfg,
                    model=model,
                    wall_seconds=_wall_seconds,
                    on_proc=_on_proc,
                )
        elif provider_name == "fake":
            kind = "fake"

            async def _drive(
                *,
                combo=combo,
                session_id=session_id,
                run_id=run_id,
                prompt_text=prompt_text,
                prompt_id=prompt_id,
                prompt_version_id=prompt_version_id,
                sweep_id=sweep_id,
                _spec=spec,
                _max_turns=eff_max_turns,
                _budget_usd=eff_budget_usd,
                _seed=eff_seed,
                _on_proc=None,
            ) -> None:
                await _run_in_process_fake(
                    spec=_spec,
                    workspace=_spec.workspace,
                    session_id=session_id,
                    run_id=run_id,
                    prompt_text=prompt_text or "",
                    prompt_id=prompt_id,
                    prompt_version_id=prompt_version_id,
                    sweep_id=sweep_id,
                    combo=combo,
                    max_turns=_max_turns,
                    budget_usd=_budget_usd,
                    seed=_seed,
                )
        elif provider_name == "openai":
            kind = "openai"

            async def _drive(
                *,
                combo=combo,
                session_id=session_id,
                run_id=run_id,
                prompt_text=prompt_text,
                prompt_id=prompt_id,
                prompt_version_id=prompt_version_id,
                sweep_id=sweep_id,
                model=combo_model,
                _spec=spec,
                _max_turns=eff_max_turns,
                _budget_usd=eff_budget_usd,
                _on_proc=None,
            ) -> None:
                from harness.providers.openai import OpenAIProvider
                from harness.tools import MCPSession

                if not model:
                    raise HTTPException(status_code=400, detail="openai provider requires a model")
                provider = OpenAIProvider(model=model)
                cfg = RunConfig(
                    provider=provider,
                    prompt=prompt_text or "solve the cube",
                    max_turns=_max_turns,
                    workspace=_spec.workspace,
                    session_id=session_id,
                    run_id=run_id,
                    prompt_id=prompt_id,
                    prompt_version_id=prompt_version_id,
                    agent_id=_spec.agent_id,
                    parent_run_id=_spec.parent_run_id,
                    sweep_id=sweep_id,
                    loop_id=_spec.loop_id,
                    iteration_index=_spec.iteration_index,
                    pricing_key=model,
                    run_meta=_inline_prompt_meta(
                        {"provider": "openai", "model": model, **combo}, prompt_text, prompt_id
                    ),
                )
                runner = Runner(budget=Budget(cap_usd=_budget_usd))
                async with MCPSession() as session:
                    await runner.run(cfg, session)
        elif provider_name == "anthropic":
            raise HTTPException(
                status_code=400,
                detail="provider 'anthropic' is not supported; use 'claude_code' (the Claude CLI subprocess path)",
            )
        else:
            raise HTTPException(
                status_code=400,
                detail=f"provider '{provider_name}' not yet wired into control plane",
            )

        async def _wrapped(
            *,
            driver=_drive,
            run_id=run_id,
            session_id=session_id,
            workspace=spec.workspace,
            kind=kind,
        ) -> None:
            try:
                if kind == "claude_code":

                    def _on_proc(p, *, _rid=run_id) -> None:
                        h = registry.get(_rid)
                        if h is not None:
                            h.proc = p

                    await driver(_on_proc=_on_proc)
                else:
                    await driver()
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001
                # Twin sinks. Stdlib logger keeps the traceback in the
                # uvicorn terminal where ops people look. observe.log_err
                # routes the same failure into debug.jsonl so the unified
                # timeline (and `fix-ui-bug` consumers) sees it next to
                # the frontend's "404 → clear focus" reaction. Pre-fix the
                # task swallowed every exception into stderr-only, which
                # left the timeline showing a launch with no events and
                # no error — indistinguishable from "still starting up"
                # for a user staring at an empty timeline.
                import logging

                from observe import log_err

                logging.getLogger("dashboard.control").exception(
                    "control launch task failed for run %s", run_id
                )
                try:
                    log_err(
                        "dashboard.control._wrapped",
                        f"launch task failed: {type(e).__name__}: {e} "
                        f"(run={run_id} session={session_id} "
                        f"workspace={workspace} kind={kind})",
                        e,
                    )
                except Exception:  # noqa: BLE001
                    # Logging must never mask the original failure.
                    pass
            finally:
                await registry.unregister(run_id)
                # Phase 3: refresh the run-index entry for this run. The
                # JSONL writer flushed the terminal event before this
                # finally runs (Run.log() is synchronous), so the next
                # /runs/recent read sees current data without an O(all)
                # walk. Best-effort; reconcile_on_startup recovers if the
                # write fails mid-update.
                try:
                    from observe import reader, run_index

                    summary = reader._summarize(observe.run_path(workspace, session_id, run_id))
                    run_index.upsert(
                        workspace,
                        {**summary, "session_id": session_id, "workspace": workspace},
                    )
                except Exception:  # noqa: BLE001
                    pass
                if publish is not None:
                    try:
                        await publish(
                            workspace,
                            {
                                "type": "run_ended",
                                "run_id": run_id,
                                "session_id": session_id,
                                "workspace": workspace,
                            },
                        )
                    except Exception:  # noqa: BLE001
                        pass

        task = asyncio.create_task(_wrapped(), name=f"control:{run_id}")
        # Loop attribution lives in `meta` so `RunRegistry.snapshot()` exposes
        # it. `stop_all` walks the registry and cancels every handle whose
        # `meta["loop_id"]` is set — no DB join needed.
        run_meta_extra: dict[str, Any] = {}
        if spec.loop_id is not None:
            run_meta_extra["loop_id"] = spec.loop_id
        if spec.iteration_index is not None:
            run_meta_extra["iteration_index"] = spec.iteration_index
        handle = RunHandle(
            run_id=run_id,
            workspace=spec.workspace,
            session_id=session_id,
            kind=kind,
            task=task,
            parent_run_id=spec.parent_run_id,
            sweep_id=sweep_id,
            started_ns=time.time_ns(),
            meta={"provider": provider_name, "model": combo_model, **combo, **run_meta_extra},
        )

        await registry.register(handle)
        if publish is not None:
            await publish(
                spec.workspace,
                {
                    "type": "run_started",
                    "run_id": run_id,
                    "session_id": session_id,
                    "workspace": spec.workspace,
                    "sweep_id": sweep_id,
                    "kind": kind,
                    "meta": handle.meta,
                },
            )
        out.append(
            {
                "run_id": run_id,
                "workspace": spec.workspace,
                "session_id": session_id,
                "sweep_id": sweep_id,
            }
        )

    return out


__all__ = [
    "LaunchSpec",
    "RunHandle",
    "RunRegistry",
    "assert_launch_allowed",
    "launch",
]
