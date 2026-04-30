"""FastMCP tools that wrap the dashboard HTTP API + UI command channel.

Each MCP tool is a thin async adapter: parse args → await
`Client.<verb>(...)` → return JSON. The split keeps tool functions
trivially pinnable in unit tests by injecting a fake `Client`. The
same `Client` is held as a module-level singleton at runtime for the
`mcp.run()` path.

Async all the way down: FastMCP runs tool handlers on its own event
loop, so a sync handler that wraps `asyncio.run()` blows up with
"asyncio.run() cannot be called from a running event loop". The
canonical FastMCP shape is `async def`.
"""

from __future__ import annotations

import asyncio
import os
import time
from typing import Any

import httpx
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("rubiks-control-mcp")


def _base_url() -> str:
    return os.environ.get("RUBIKS_DASHBOARD_URL", "http://127.0.0.1:8000").rstrip("/")


class Client:
    """Async HTTP client façade for FastMCP tool bodies.

    Per-call AsyncClient construction is deliberate: a long-lived
    AsyncClient binds to the event loop it was created on and would
    leak across loops if a tool was called from a different one.
    Per-call clients are cheap (~1ms) and avoid that class of bug.
    """

    def __init__(
        self,
        base_url: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = (base_url or _base_url()).rstrip("/")
        self._transport = transport

    def _client(self) -> httpx.AsyncClient:
        if self._transport is not None:
            return httpx.AsyncClient(base_url=self.base_url, transport=self._transport)
        return httpx.AsyncClient(base_url=self.base_url, timeout=10.0)

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> Any:
        async with self._client() as c:
            r = await c.request(method, path, json=json, params=params)
            if r.status_code >= 400:
                # Surface the dashboard's `detail` field if present —
                # that's what humanizeApiError reads on the frontend
                # and what gives the LLM a useful tool-result shape.
                try:
                    detail = r.json().get("detail")
                except Exception:  # noqa: BLE001
                    detail = r.text
                raise httpx.HTTPStatusError(
                    f"HTTP {r.status_code}: {detail}", request=r.request, response=r
                )
            if r.headers.get("content-type", "").startswith("application/json"):
                return r.json()
            return r.text

    # ---- Health / read --------------------------------------------------

    async def health(self) -> dict[str, Any]:
        return await self._request("GET", "/healthz")

    async def list_workspaces(self) -> list[dict[str, Any]]:
        return await self._request("GET", "/api/workspaces")

    async def get_workspace(self, workspace: str) -> dict[str, Any]:
        return await self._request("GET", f"/api/workspaces/{workspace}")

    async def create_workspace(
        self, id: str, name: str | None = None
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            "/api/workspaces",
            json={"id": id, "name": name or id},
        )

    async def delete_workspace(self, workspace: str) -> dict[str, Any]:
        return await self._request("DELETE", f"/api/workspaces/{workspace}")

    # ---- Prompts --------------------------------------------------------

    async def list_prompts(self, workspace: str) -> list[dict[str, Any]]:
        return await self._request("GET", f"/api/workspaces/{workspace}/prompts")

    async def get_prompt(self, workspace: str, prompt_id: str) -> dict[str, Any]:
        return await self._request(
            "GET", f"/api/workspaces/{workspace}/prompts/{prompt_id}"
        )

    async def create_prompt(
        self,
        workspace: str,
        name: str,
        body: str,
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            f"/api/workspaces/{workspace}/prompts",
            json={"name": name, "body": body},
        )

    async def add_prompt_version(
        self,
        workspace: str,
        prompt_id: str,
        body: str,
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            f"/api/workspaces/{workspace}/prompts",
            json={"id": prompt_id, "body": body},
        )

    async def delete_prompt(self, workspace: str, prompt_id: str) -> dict[str, Any]:
        return await self._request(
            "DELETE", f"/api/workspaces/{workspace}/prompts/{prompt_id}"
        )

    # ---- Agents ---------------------------------------------------------

    async def list_agents(self, workspace: str) -> list[dict[str, Any]]:
        return await self._request("GET", f"/api/workspaces/{workspace}/agents")

    async def get_agent(self, workspace: str, agent_id: str) -> dict[str, Any]:
        return await self._request(
            "GET", f"/api/workspaces/{workspace}/agents/{agent_id}"
        )

    async def create_agent(
        self,
        workspace: str,
        name: str,
        provider: str,
        model: str | None = None,
        prompt_id: str | None = None,
        kind: str = "solver",
        tool_set: str = "cube",
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "name": name,
            "provider": provider,
            "kind": kind,
            "tool_set": tool_set,
        }
        if model is not None:
            body["model"] = model
        if prompt_id is not None:
            body["prompt_id"] = prompt_id
        return await self._request(
            "POST", f"/api/workspaces/{workspace}/agents", json=body
        )

    async def delete_agent(self, workspace: str, agent_id: str) -> dict[str, Any]:
        return await self._request(
            "DELETE", f"/api/workspaces/{workspace}/agents/{agent_id}"
        )

    # ---- Runs -----------------------------------------------------------

    async def launch_run(
        self,
        workspace: str,
        provider: str,
        prompt_id: str,
        agent_id: str | None = None,
        model: str | None = None,
        prompt_version_id: str | None = None,
        max_turns: int = 20,
        budget_usd: float = 0.05,
        fake_seed: int | None = None,
        fake_scenario: str | None = None,
    ) -> list[dict[str, Any]]:
        body: dict[str, Any] = {
            "workspace": workspace,
            "provider": provider,
            "prompt_id": prompt_id,
            "max_turns": max_turns,
            "config_override": {"budget_usd": budget_usd},
        }
        if agent_id is not None:
            body["agent_id"] = agent_id
        if model is not None:
            body["model"] = model
        if prompt_version_id is not None:
            body["prompt_version_id"] = prompt_version_id
        if fake_seed is not None:
            body["fake_seed"] = fake_seed
        if fake_scenario is not None:
            body["fake_scenario"] = fake_scenario
        return await self._request(
            "POST", f"/api/workspaces/{workspace}/runs", json=body
        )

    async def cancel_run(self, run_id: str) -> dict[str, Any]:
        return await self._request("POST", f"/api/runs/{run_id}/cancel", json={})

    async def get_active_runs(self) -> list[dict[str, Any]]:
        return await self._request("GET", "/api/runs/active")

    async def get_recent_runs(
        self, workspace: str, limit: int = 50
    ) -> list[dict[str, Any]]:
        return await self._request(
            "GET",
            f"/api/workspaces/{workspace}/runs/recent",
            params={"limit": limit},
        )

    async def get_summary(
        self, workspace: str, session_id: str, run_id: str
    ) -> dict[str, Any]:
        return await self._request(
            "GET",
            f"/api/workspaces/{workspace}/sessions/{session_id}/runs/{run_id}/summary",
        )

    async def get_state(
        self, workspace: str, session_id: str, run_id: str
    ) -> dict[str, Any]:
        return await self._request(
            "GET",
            f"/api/workspaces/{workspace}/sessions/{session_id}/runs/{run_id}/state",
        )

    async def get_run_events(
        self, workspace: str, session_id: str, run_id: str
    ) -> list[dict[str, Any]]:
        # Dashboard wraps the events list as `{events: [...]}`; unwrap so
        # the LLM-facing return matches the docstring ("Read every event").
        # The dashboard's TraceTree keys live websocket events as
        # `${run_id}-${ts_ns}-${kind}`. The REST detail events may omit
        # run_id because the JSONL stores only event-local fields, so enrich
        # here and expose `event_id` for direct `ui_focus_event(event_id)` use.
        envelope = await self._request(
            "GET",
            f"/api/workspaces/{workspace}/sessions/{session_id}/runs/{run_id}",
        )
        events = []
        for raw in envelope.get("events", []):
            event = dict(raw)
            event.setdefault("run_id", run_id)
            if "event_id" not in event and "ts_ns" in event and "kind" in event:
                event["event_id"] = f"{event['run_id']}-{event['ts_ns']}-{event['kind']}"
            events.append(event)
        return events

    async def wait_run(
        self,
        workspace: str,
        session_id: str,
        run_id: str,
        timeout_s: float = 120.0,
        poll_s: float = 0.5,
    ) -> dict[str, Any]:
        """Block until `run_id` drains from `/api/runs/active`, then
        return the final summary. The missing ergonomic — three
        sequential tool calls (launch → wait → inspect) instead of an
        LLM-side polling loop. Returns the summary dict; on timeout
        returns the most recent summary with a `wait_timed_out: true`
        marker the LLM can branch on.
        """
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            active = await self._request("GET", "/api/runs/active")
            still_running = any(h.get("run_id") == run_id for h in active)
            if not still_running:
                return await self._request(
                    "GET",
                    f"/api/workspaces/{workspace}/sessions/{session_id}/runs/{run_id}/summary",
                )
            await asyncio.sleep(poll_s)
        # Timeout: best-effort fetch of the in-progress summary
        # (the warmup-grace stub still returns 200, so this won't
        # raise even mid-flight).
        summary = await self._request(
            "GET",
            f"/api/workspaces/{workspace}/sessions/{session_id}/runs/{run_id}/summary",
        )
        return {**summary, "wait_timed_out": True}

    # ---- Evolution loops -------------------------------------------------

    async def list_loops(self, workspace: str) -> list[dict[str, Any]]:
        return await self._request(
            "GET", f"/api/workspaces/{workspace}/loops"
        )

    async def get_loop(self, workspace: str, loop_id: str) -> dict[str, Any]:
        return await self._request(
            "GET", f"/api/workspaces/{workspace}/loops/{loop_id}"
        )

    async def start_loop(
        self,
        workspace: str,
        *,
        target_prompt_id: str,
        orchestrator_agent_id: str,
        solver_agent_id: str,
        iteration_budget: int,
        cost_budget_usd: float,
        score_target: float | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "target_prompt_id": target_prompt_id,
            "orchestrator_agent_id": orchestrator_agent_id,
            "solver_agent_id": solver_agent_id,
            "iteration_budget": iteration_budget,
            "cost_budget_usd": cost_budget_usd,
        }
        if score_target is not None:
            body["score_target"] = score_target
        return await self._request(
            "POST", f"/api/workspaces/{workspace}/loops", json=body
        )

    async def cancel_loop(
        self, workspace: str, loop_id: str
    ) -> dict[str, Any]:
        return await self._request(
            "DELETE", f"/api/workspaces/{workspace}/loops/{loop_id}"
        )

    async def stop_all_loops_workspace(
        self, workspace: str
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            f"/api/workspaces/{workspace}/loops/stop_all",
            json={},
        )

    async def stop_all_loops_global(self) -> dict[str, Any]:
        return await self._request("POST", "/api/loops/stop_all", json={})

    # ---- Player-piano UI commands ---------------------------------------

    async def ui_command(
        self, type_: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            "/api/ui/command",
            json={"type": type_, "payload": payload},
        )

    async def ui_get_state(self) -> dict[str, Any]:
        return await self._request("GET", "/api/ui/state")


# Module-level singleton. Tests construct their own Client; the MCP
# runtime path goes through this one. `_set_client` lets tests stub
# the singleton in place if they prefer that pattern.
_client = Client()


def _set_client(c: Client) -> None:
    global _client
    _client = c


# ---- Tool registrations ---------------------------------------------------


@mcp.tool()
async def dashboard_health() -> dict[str, Any]:
    """Return `{ok: true}` if the dashboard is reachable. Use this to
    confirm RUBIKS_DASHBOARD_URL is correct before calling other tools.
    """
    return await _client.health()


@mcp.tool()
async def list_workspaces() -> list[dict[str, Any]]:
    """List every workspace in the dashboard's data dir."""
    return await _client.list_workspaces()


@mcp.tool()
async def get_workspace(workspace: str) -> dict[str, Any]:
    """Read one workspace's record (id, name, defaults, timestamps)."""
    return await _client.get_workspace(workspace)


@mcp.tool()
async def create_workspace(id: str, name: str | None = None) -> dict[str, Any]:
    """Create a new workspace. Returns 409 if the id already exists —
    use `get_workspace(id)` first if you want to upsert semantics."""
    return await _client.create_workspace(id, name)


@mcp.tool()
async def delete_workspace(workspace: str) -> dict[str, Any]:
    """Delete a workspace. **Destructive**: full rmtree of the workspace
    dir. The `default` workspace cannot be deleted. Cancels any active
    runs in the workspace before unlinking files.
    """
    return await _client.delete_workspace(workspace)


@mcp.tool()
async def list_prompts(workspace: str) -> list[dict[str, Any]]:
    """List the head version of every prompt in the workspace."""
    return await _client.list_prompts(workspace)


@mcp.tool()
async def get_prompt(workspace: str, prompt_id: str) -> dict[str, Any]:
    """Read one prompt with its full version history."""
    return await _client.get_prompt(workspace, prompt_id)


@mcp.tool()
async def create_prompt(
    workspace: str,
    name: str,
    body: str,
) -> dict[str, Any]:
    """Create a brand-new prompt at version 1. Returns the prompt
    record including `id` and `head_version_id`.
    """
    return await _client.create_prompt(workspace, name, body)


@mcp.tool()
async def add_prompt_version(
    workspace: str, prompt_id: str, body: str
) -> dict[str, Any]:
    """Append a new version to an existing prompt. Returns the prompt
    record with the new version added (and `head_version_id` advanced).
    """
    return await _client.add_prompt_version(workspace, prompt_id, body)


@mcp.tool()
async def delete_prompt(workspace: str, prompt_id: str) -> dict[str, Any]:
    """Delete a prompt and all its versions."""
    return await _client.delete_prompt(workspace, prompt_id)


@mcp.tool()
async def list_agents(workspace: str) -> list[dict[str, Any]]:
    """List every agent (provider, model, prompt_id) defined in the workspace."""
    return await _client.list_agents(workspace)


@mcp.tool()
async def get_agent(workspace: str, agent_id: str) -> dict[str, Any]:
    """Read one agent's record."""
    return await _client.get_agent(workspace, agent_id)


@mcp.tool()
async def create_agent(
    workspace: str,
    name: str,
    provider: str,
    model: str | None = None,
    prompt_id: str | None = None,
    kind: str = "solver",
    tool_set: str = "cube",
) -> dict[str, Any]:
    """Create an agent. `provider` is one of openai / claude_code / fake.
    `model` is required for openai and claude_code; omit for fake.
    `prompt_id` optional — agents without prompts inherit the workspace
    default at launch time.

    `kind` is a label, free-form. Two conventions today:
    - `"solver"` (default) — drives a cube-solving run.
    - `"orchestrator"` — drives an evolution loop. Pass this when
      creating the orchestrator agent for `start_loop`.
    """
    return await _client.create_agent(
        workspace, name, provider, model, prompt_id, kind, tool_set
    )


@mcp.tool()
async def delete_agent(workspace: str, agent_id: str) -> dict[str, Any]:
    """Delete an agent."""
    return await _client.delete_agent(workspace, agent_id)


@mcp.tool()
async def launch_run(
    workspace: str,
    provider: str,
    prompt_id: str,
    agent_id: str | None = None,
    model: str | None = None,
    prompt_version_id: str | None = None,
    max_turns: int = 20,
    budget_usd: float = 0.05,
    fake_seed: int | None = None,
    fake_scenario: str | None = None,
) -> list[dict[str, Any]]:
    """Launch a run. Returns immediately with a list of
    `[{run_id, session_id, workspace, sweep_id}]` (single-element list
    for a single run; longer for sweeps with axes).

    **Pass `provider` and `model` explicitly** even when the agent
    already has them — workspace defaults beat agent defaults.

    For a quick smoke test without API keys, use `provider="fake"` +
    `fake_scenario="perfect"`. The run drains in <1s and writes events
    to JSONL exactly the same way real provider runs do.
    """
    return await _client.launch_run(
        workspace=workspace,
        provider=provider,
        prompt_id=prompt_id,
        agent_id=agent_id,
        model=model,
        prompt_version_id=prompt_version_id,
        max_turns=max_turns,
        budget_usd=budget_usd,
        fake_seed=fake_seed,
        fake_scenario=fake_scenario,
    )


@mcp.tool()
async def wait_run(
    workspace: str,
    session_id: str,
    run_id: str,
    timeout_s: float = 120.0,
    poll_s: float = 0.5,
) -> dict[str, Any]:
    """Block until the run drains, then return the final summary.

    Polls `/api/runs/active` at `poll_s` cadence (default 0.5s) until
    the run id leaves the active set, then fetches `/summary`. On
    timeout, returns the in-progress summary with `wait_timed_out: true`
    so the caller can branch on it.

    This is the preferred ergonomic over polling from the agent side —
    one tool call replaces a polling loop.
    """
    return await _client.wait_run(workspace, session_id, run_id, timeout_s, poll_s)


@mcp.tool()
async def cancel_run(run_id: str) -> dict[str, Any]:
    """Cancel an in-flight run (and its descendants in a sweep)."""
    return await _client.cancel_run(run_id)


@mcp.tool()
async def get_active_runs() -> list[dict[str, Any]]:
    """List every in-flight run across all workspaces."""
    return await _client.get_active_runs()


@mcp.tool()
async def get_recent_runs(workspace: str, limit: int = 50) -> list[dict[str, Any]]:
    """List the most recent runs in `workspace`. Each entry is a
    summary roll-up (status, turns, tokens, cost, started_ns)."""
    return await _client.get_recent_runs(workspace, limit)


@mcp.tool()
async def get_summary(workspace: str, session_id: str, run_id: str) -> dict[str, Any]:
    """Get the full summary for one run (status, final_facelet,
    is_solved, turns, tokens, cost, duration). For a freshly-launched
    run that hasn't flushed JSONL yet, the dashboard returns a stub
    with `status: "starting"`."""
    return await _client.get_summary(workspace, session_id, run_id)


@mcp.tool()
async def get_state(workspace: str, session_id: str, run_id: str) -> dict[str, Any]:
    """Get the cube facelet at the run's current point — the
    most-recent `result_state` from the JSONL events."""
    return await _client.get_state(workspace, session_id, run_id)


@mcp.tool()
async def get_run_events(
    workspace: str, session_id: str, run_id: str
) -> list[dict[str, Any]]:
    """Read every event from the run's JSONL (run_start, tool_call,
    run_end, etc.). Useful for inspecting the agent's tool-call
    sequence after a run completes.
    """
    return await _client.get_run_events(workspace, session_id, run_id)


# ---- Evolution loops ------------------------------------------------------


@mcp.tool()
async def list_loops(workspace: str) -> list[dict[str, Any]]:
    """List every evolution loop in `workspace` — both running and
    terminal. Each entry includes the loop's running totals
    (`cost_used_usd`, `tokens_in/out_total`, iteration count) so you
    can see live spend without a second fetch.
    """
    return await _client.list_loops(workspace)


@mcp.tool()
async def get_loop(workspace: str, loop_id: str) -> dict[str, Any]:
    """Read one loop with its full iteration history. Each iteration
    carries `score`, `is_solved`, `cost_usd` (solver), and
    `orchestrator_cost_usd`. The loop's top-level `status` is one of:
    `running`, `done`, `cancelled`, `failed`, `budget_exhausted`.
    """
    return await _client.get_loop(workspace, loop_id)


@mcp.tool()
async def start_loop(
    workspace: str,
    target_prompt_id: str,
    orchestrator_agent_id: str,
    solver_agent_id: str,
    iteration_budget: int,
    cost_budget_usd: float,
    score_target: float | None = None,
) -> dict[str, Any]:
    """Start an LLM-driven evolution loop on `target_prompt_id`.

    **THIS LOOP SPENDS REAL MONEY ON EVERY ITERATION.** The orchestrator
    agent makes one LLM call per iteration to propose a new prompt
    body; the solver agent then runs against it. Both calls bill.

    `cost_budget_usd` is REQUIRED — there is no default. Pick a number
    you are genuinely OK losing entirely. The dashboard checks the
    rolling cumulative spend before every iteration and refuses to
    launch the next sub-run if the budget has been hit, regardless of
    whether the user is watching. `iteration_budget` is the second
    safety: max iterations even if cost stays low.

    `orchestrator_agent_id` should reference an agent created with
    `kind="orchestrator"` (informational today; future-proof).

    `solver_agent_id` is the agent that runs the target prompt each
    iteration. Typically a regular `kind="solver"` agent.

    `score_target` is optional — when set, the loop terminates early
    on the first iteration whose score crosses the threshold. Score
    today is `is_solved * 1 / (1 + cost_usd)`, range [0, 1].

    The call returns the loop record (with `id`) immediately. Watch
    progress by polling `get_loop(workspace, loop_id)` until
    `status != "running"`, OR subscribe to `/ws/workspaces/{ws}` for
    `loop_iteration_started` / `loop_iteration_completed` /
    `loop_spend_updated` / `loop_ended` events.

    Stop early with `cancel_loop(workspace, loop_id)`. If something
    goes systemically wrong, hit `stop_all_loops_global()` — that is
    the user's last-resort kill switch and terminates EVERY loop
    everywhere.
    """
    return await _client.start_loop(
        workspace,
        target_prompt_id=target_prompt_id,
        orchestrator_agent_id=orchestrator_agent_id,
        solver_agent_id=solver_agent_id,
        iteration_budget=iteration_budget,
        cost_budget_usd=cost_budget_usd,
        score_target=score_target,
    )


@mcp.tool()
async def cancel_loop(workspace: str, loop_id: str) -> dict[str, Any]:
    """Stop one loop. Cancels the orchestrator's task and terminates
    its in-flight solver sub-run. Idempotent — a second call on an
    already-cancelled loop returns `{stopped: [], orphaned: []}`
    without error.

    Returns `{stopped: [run_id, ...], orphaned: [run_id, ...]}`.
    `orphaned` is non-empty only when a sub-run resisted termination —
    extremely rare with the fake provider, possible with claude_code's
    subprocess if SIGTERM is ignored.
    """
    return await _client.cancel_loop(workspace, loop_id)


@mcp.tool()
async def stop_all_loops_workspace(workspace: str) -> dict[str, Any]:
    """Stop every running loop in `workspace`. Same shape as
    `cancel_loop` but workspace-scoped. Use when one workspace is
    misbehaving but you want to leave loops in other workspaces alone.
    """
    return await _client.stop_all_loops_workspace(workspace)


@mcp.tool()
async def stop_all_loops_global() -> dict[str, Any]:
    """**EMERGENCY STOP** — terminate every running loop in EVERY
    workspace and kill every loop-attributed sub-run. The user's
    last-resort lever; use it when something is spending money that
    shouldn't be.

    Returns inside ~6 seconds with
    `{stopped: [run_id, ...], orphaned: [run_id, ...]}`. Idempotent —
    safe to call repeatedly. Does not depend on the WebSocket broker
    being healthy: it walks the in-memory run registry and writes
    terminal status to disk before broadcasting.

    If `orphaned` is non-empty, a sub-run process resisted SIGTERM
    even after a hard kill — at that point the only remaining lever
    is restarting the dashboard process. Surface the orphaned ids to
    the user so they can investigate.
    """
    return await _client.stop_all_loops_global()


# ---- Player-piano UI commands ---------------------------------------------


@mcp.tool()
async def ui_navigate_to_run(
    workspace: str, session_id: str, run_id: str
) -> dict[str, Any]:
    """Tell every open dashboard tab to focus this run. The dashboard
    switches to timeline view and selects the run; the cube,
    timestrip, trace tree, and inspector all populate.

    Requires the user has "follow LLM" toggled on (default: on).

    Every `ui_*` tool returns `{ok, type, delivered_to}`. If
    `delivered_to == 0` no dashboard tab is currently subscribed —
    tell the user to refresh / open the dashboard before continuing
    a player-piano sequence. Use `ui_get_state` to verify what the
    dashboard most recently received.
    """
    return await _client.ui_command(
        "navigate",
        {"workspace": workspace, "session_id": session_id, "run_id": run_id},
    )


@mcp.tool()
async def ui_navigate_to_prompt(
    workspace: str, prompt_id: str, version_id: str | None = None
) -> dict[str, Any]:
    """Switch the dashboard to prompts view and focus this prompt.
    Pass `version_id` to also pre-select that version in the version list.
    """
    payload: dict[str, Any] = {"workspace": workspace, "prompt_id": prompt_id}
    if version_id is not None:
        payload["version_id"] = version_id
    # Implemented as two commands: set view first, then select the
    # prompt/version. `navigate` is run-shaped; using a prompt-shaped
    # verb keeps the payload from being silently dropped.
    await _client.ui_command("set_view", {"mode": "prompts"})
    return await _client.ui_command("set_active_prompt", payload)


@mcp.tool()
async def ui_set_view_mode(mode: str) -> dict[str, Any]:
    """Switch between `"timeline"`, `"prompts"`, or `"docs"` view in
    every open dashboard tab."""
    if mode not in ("timeline", "prompts", "docs"):
        raise ValueError(
            f"mode must be 'timeline', 'prompts', or 'docs', got {mode!r}"
        )
    return await _client.ui_command("set_view", {"mode": mode})


@mcp.tool()
async def ui_set_workspace(workspace: str) -> dict[str, Any]:
    """Switch the dashboard's active workspace. Clears any focused
    run, session, and active prompt — the workspace setter on the
    frontend already enforces those cascades."""
    return await _client.ui_command("set_workspace", {"workspace": workspace})


@mcp.tool()
async def ui_set_active_prompt(
    workspace: str, prompt_id: str, version_id: str | None = None
) -> dict[str, Any]:
    """Focus a prompt in the dashboard, optionally pinning a version.
    This is the prompt-shaped counterpart to run navigation; it does
    not change view mode on its own, so pair with `ui_set_view_mode("prompts")`
    or call `ui_navigate_to_prompt` for the combined helper."""
    payload: dict[str, Any] = {"workspace": workspace, "prompt_id": prompt_id}
    if version_id is not None:
        payload["version_id"] = version_id
    return await _client.ui_command("set_active_prompt", payload)


@mcp.tool()
async def ui_set_compare(
    workspace: str, prompt_id: str, version_a: str, version_b: str
) -> dict[str, Any]:
    """Open the prompts view to `prompt_id` and pre-select two
    versions for comparison — the Diff tab unlocks automatically."""
    return await _client.ui_command(
        "set_compare",
        {
            "workspace": workspace,
            "prompt_id": prompt_id,
            "version_a": version_a,
            "version_b": version_b,
        },
    )


@mcp.tool()
async def ui_scrub_to(t: int) -> dict[str, Any]:
    """Move the dashboard's playhead to absolute wall-clock time `t`
    (in ns — same scale as `event.ts_ns` from `get_run_events`).
    Use during a narration sequence to walk the timeline event by
    event — the cube animates moves up to that point, the trace
    tree highlights the active row, and `ui_set_playing(false)`
    pairs with this to pause for explanation.

    Pre-condition: a run must already be focused (call
    `ui_navigate_to_run` first). The setter clamps to the run's
    domain and disengages auto-follow."""
    return await _client.ui_command("scrub_to", {"t": t})


@mcp.tool()
async def ui_focus_event(event_id: str) -> dict[str, Any]:
    """Highlight a specific event in the trace tree + Inspector. The
    accent-bar rail lights on the matching row and the Inspector
    switches to event-focused mode. Pair with `ui_scrub_to` to point
    at "what happened at this moment."

    `event_id` is the UI focus key returned on each item from
    `get_run_events`."""
    return await _client.ui_command("focus_event", {"event_id": event_id})


@mcp.tool()
async def ui_set_playing(playing: bool) -> dict[str, Any]:
    """Start or pause the dashboard's playback (advances `currentT`
    automatically using the configured playback speed). Use to pause
    for narration, then resume."""
    return await _client.ui_command("set_playing", {"playing": playing})


@mcp.tool()
async def ui_set_sidebar_tab(tab: str) -> dict[str, Any]:
    """Switch the sidebar between `runs` (recent runs list) and
    `library` (workspace tree). Use to point the user at the
    library when introducing prompts/agents, then back to runs
    when launching."""
    if tab not in ("runs", "library"):
        raise ValueError(f"tab must be 'runs' or 'library', got {tab!r}")
    return await _client.ui_command("set_sidebar_tab", {"tab": tab})


@mcp.tool()
async def ui_set_vd_tab(tab: str) -> dict[str, Any]:
    """Switch the prompts-view version-detail pane between `body`
    (read/edit the prompt body), `runs` (every run that used this
    version), `diff` (compare two versions; only valid when two are
    selected via `ui_set_compare`), and `iterations` (every loop's
    iteration table for this prompt)."""
    if tab not in ("body", "runs", "diff", "iterations"):
        raise ValueError(
            f"tab must be 'body', 'runs', 'diff' or 'iterations', got {tab!r}"
        )
    return await _client.ui_command("set_vd_tab", {"tab": tab})


@mcp.tool()
async def ui_open_dialog(dialog: str) -> dict[str, Any]:
    """Open a named dashboard dialog. Names: `launcher` (run-launch
    panel), `wizard` (prompt → agent → run flow), `new_workspace`
    (create-workspace), `mobile_nav` (mobile sidebar)."""
    return await _client.ui_command("open_dialog", {"dialog": dialog})


@mcp.tool()
async def ui_close_dialog(dialog: str) -> dict[str, Any]:
    """Close a named dashboard dialog. Same name set as
    `ui_open_dialog`."""
    return await _client.ui_command("close_dialog", {"dialog": dialog})


@mcp.tool()
async def ui_get_state() -> dict[str, Any]:
    """Read back what the dashboard's player-piano channel is currently
    showing. Returns `{last_command, subscriber_count}`:

    - `last_command` — the most recent UI command published over
      `/ws/ui` (`{type, payload, ts_ns}`), or `null` if nothing has
      been published since server start.
    - `subscriber_count` — number of dashboard tabs currently
      connected to `/ws/ui`. `0` means no one would see a command
      published right now; ask the user to open / refresh the
      dashboard.

    Use this to verify a sequence landed before continuing, or to
    diagnose why a player-piano sequence appeared to have no effect."""
    return await _client.ui_get_state()


__all__ = ["mcp", "Client", "_set_client", "_client"]
