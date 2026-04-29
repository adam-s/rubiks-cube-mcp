"""Control-plane API tests: prompts, agents, runs, cancel, active, gate."""

from __future__ import annotations

import asyncio
import json
import time

import observe
import pytest
from dashboard import api as api_mod
from dashboard.app import app
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient


@pytest.fixture(autouse=True)
def fresh_registry():
    api_mod.registry._by_id.clear()
    yield
    api_mod.registry._by_id.clear()


@pytest.fixture
def gate_on(monkeypatch):
    monkeypatch.setenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", "1")
    yield


@pytest.fixture
def gate_off(monkeypatch):
    monkeypatch.delenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", raising=False)
    yield


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def _async_client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def test_safety_gate_off_blocks_mutations(gate_off, isolated_data_dir):
    c = TestClient(app)
    r = c.post("/api/workspaces/default/runs", json={})
    assert r.status_code == 403
    r = c.post("/api/workspaces/default/prompts", json={"name": "x", "body": "y"})
    assert r.status_code == 403
    r = c.post("/api/workspaces/default/agents", json={"name": "x", "provider": "fake"})
    assert r.status_code == 403


def test_prompts_crud_with_versioning(gate_on, isolated_data_dir):
    c = TestClient(app)
    r = c.post(
        "/api/workspaces/default/prompts",
        json={"name": "p1", "body": "v1 body"},
    )
    assert r.status_code == 200
    doc = r.json()
    assert doc["versions"][0]["version"] == 1
    pid = doc["id"]

    # Identical body: idempotent.
    r2 = c.post(
        "/api/workspaces/default/prompts",
        json={"id": pid, "name": "p1", "body": "v1 body"},
    )
    assert r2.status_code == 200
    assert r2.json()["head_version_id"] == doc["head_version_id"]

    # Body change: new version.
    r3 = c.post(
        "/api/workspaces/default/prompts",
        json={"id": pid, "name": "p1", "body": "v2 body"},
    )
    assert r3.status_code == 200
    doc3 = r3.json()
    assert len(doc3["versions"]) == 2

    # GET single + list.
    g = c.get(f"/api/workspaces/default/prompts/{pid}").json()
    assert g["id"] == pid
    lst = c.get("/api/workspaces/default/prompts").json()
    assert any(p["id"] == pid for p in lst)


def test_agents_crud(gate_on, isolated_data_dir):
    c = TestClient(app)
    r = c.post(
        "/api/workspaces/default/agents",
        json={"name": "solver", "provider": "fake", "model": "m1"},
    )
    assert r.status_code == 200
    aid = r.json()["id"]

    r2 = c.patch(
        f"/api/workspaces/default/agents/{aid}",
        json={"model": "m2"},
    )
    assert r2.status_code == 200
    assert r2.json()["model"] == "m2"

    g = c.get(f"/api/workspaces/default/agents/{aid}").json()
    assert g["model"] == "m2"

    lst = c.get("/api/workspaces/default/agents").json()
    assert any(a["id"] == aid for a in lst)


async def _wait_for_empty_active(c: AsyncClient, timeout: float = 15.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        await asyncio.sleep(0.05)
        r = await c.get("/api/runs/active")
        if r.json() == []:
            return
    raise AssertionError("active runs did not drain in time")


@pytest.mark.anyio
async def test_launch_single_fake_run(gate_on, isolated_data_dir):
    async with _async_client() as c:
        body = {
            "provider": "fake",
            "fake_scenario": "perfect",
            "fake_seed": 7,
        }
        r = await c.post("/api/workspaces/default/runs", json=body)
        assert r.status_code == 200, r.text
        out = r.json()
        assert len(out) == 1
        assert out[0]["workspace"] == "default"
        assert out[0]["session_id"]

        await _wait_for_empty_active(c)
        recent = (await c.get("/api/workspaces/default/runs/recent")).json()
        assert len(recent) == 1
        assert recent[0]["status"] in {"solved", "abandoned", "max_turns", "cheated"}


@pytest.mark.anyio
async def test_summary_returns_starting_stub_during_launch_warmup(gate_on, isolated_data_dir):
    """Pre-fix: a freshly-launched run was in the registry but its
    JSONL hadn't been flushed yet — `/summary` returned 404 for the
    first ~30–500ms, the browser logged 3+ `console.error` lines per
    successful launch, and the timeline looked broken in DevTools
    even though the run was running fine.

    The warmup grace returns 200 with `status: "starting"` when the
    run is in the in-memory registry but the JSONL doesn't exist on
    disk yet. The genuine stale-URL case (no JSONL, no registry
    entry) still 404s so RunInspector's stale-URL self-heal still
    fires.
    """
    from dashboard.api import registry as _registry
    from dashboard.control import RunHandle

    # Plant a registered-but-not-flushed run by hand. The control
    # path normally does this between `asyncio.create_task(_wrapped)`
    # and the run's first `observe.start_run` call — exactly the
    # window we're papering over.
    workspace = "default"
    session_id = "1700000000-warmup-sess"
    run_id = "1700000000-warmup-run"
    handle = RunHandle(
        run_id=run_id,
        workspace=workspace,
        session_id=session_id,
        kind="openai",
        task=None,  # type: ignore[arg-type]
        parent_run_id=None,
        sweep_id=None,
        started_ns=1700000000_000000000,
        meta={"provider": "openai", "model": "gpt-4o-mini", "agent_id": "ag-1"},
    )
    await _registry.register(handle)
    try:
        async with _async_client() as c:
            r = await c.get(
                f"/api/workspaces/{workspace}/sessions/{session_id}/runs/{run_id}/summary"
            )
            assert r.status_code == 200, r.text
            body = r.json()
            assert body["status"] == "starting"
            assert body["run_id"] == run_id
            assert body["provider"] == "openai"
            assert body["model"] == "gpt-4o-mini"
            assert body["turns"] == 0
            assert body["ended_ns"] is None

            # Notes endpoint should also gracefully return the empty
            # shape during warmup — pre-fix it 404'd on the missing
            # JSONL the same way.
            n = await c.get(
                f"/api/workspaces/{workspace}/sessions/{session_id}/runs/{run_id}/notes"
            )
            assert n.status_code == 200, n.text
            assert n.json() == {
                "run_id": run_id,
                "label": "",
                "tags": [],
                "score": None,
                "comments": [],
                "updated_ns": 0,
            }
    finally:
        await _registry.unregister(run_id)


@pytest.mark.anyio
async def test_summary_404s_when_run_neither_on_disk_nor_in_registry(gate_on, isolated_data_dir):
    """The warmup grace must NOT mask genuinely stale URLs (a run that
    was deleted, a tuple from a different workspace's bookmark, etc.).
    No JSONL on disk and no registry entry → 404, so RunInspector's
    stale-URL self-heal still clears focus.
    """
    async with _async_client() as c:
        r = await c.get(
            "/api/workspaces/default/sessions/no-such-sess/runs/no-such-run/summary"
        )
        assert r.status_code == 404, r.text


@pytest.mark.anyio
async def test_launch_openai_without_api_key_returns_400(gate_on, isolated_data_dir, monkeypatch):
    """Pre-fix: POST /runs with provider=openai and no OPENAI_API_KEY in
    env returned 200 with a run_id, then the async _drive crashed inside
    `OpenAIProvider()` and the exception was swallowed by stdlib logging
    only. The frontend wizard navigated to timeline, ran nothing, and
    showed an empty inspector — indistinguishable from "still starting"
    for a user staring at the screen.

    The synchronous validation block in `control.py` now mirrors the
    pre-existing model check: the launch endpoint refuses with a
    400 + human-readable message before spawning any task, so the
    wizard's `humanizeApiError` surfaces it inline.
    """
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    async with _async_client() as c:
        r = await c.post(
            "/api/workspaces/default/runs",
            json={"provider": "openai", "model": "gpt-4o-mini"},
        )
        assert r.status_code == 400, r.text
        detail = r.json()["detail"]
        assert "OPENAI_API_KEY" in detail
        # Must NOT have created a run id — the dead-run-with-no-events
        # shape is what we're killing.
        recent = (await c.get("/api/workspaces/default/runs/recent")).json()
        assert recent == [], f"unexpected runs: {recent}"


@pytest.mark.anyio
async def test_launch_sweep_cartesian_count(gate_on, isolated_data_dir):
    async with _async_client() as c:
        body = {
            "provider": "fake",
            "fake_scenario": "perfect",
            "axes": {"seed": [1, 2, 3]},
        }
        r = await c.post("/api/workspaces/default/runs", json=body)
        assert r.status_code == 200, r.text
        out = r.json()
        assert len(out) == 3
        sweep_ids = {row["sweep_id"] for row in out}
        assert len(sweep_ids) == 1 and None not in sweep_ids
        # Cancel the sweep tasks so the test exits cleanly.
        for row in out:
            await api_mod.registry.cancel(row["run_id"])


@pytest.mark.anyio
async def test_launch_sweep_two_axes_cartesian(gate_on, isolated_data_dir):
    async with _async_client() as c:
        body = {
            "provider": "fake",
            "fake_scenario": "perfect",
            "axes": {"seed": [1, 2], "model": ["m1", "m2"]},
        }
        r = await c.post("/api/workspaces/default/runs", json=body)
        assert r.status_code == 200, r.text
        assert len(r.json()) == 4
        for row in r.json():
            await api_mod.registry.cancel(row["run_id"])


@pytest.mark.anyio
async def test_launch_with_agent_resolves_prompt(gate_on, isolated_data_dir):
    async with _async_client() as c:
        p = (
            await c.post(
                "/api/workspaces/default/prompts",
                json={"name": "agent prompt", "body": "scramble then solve"},
            )
        ).json()
        a = (
            await c.post(
                "/api/workspaces/default/agents",
                json={"name": "fake-solver", "provider": "fake", "prompt_id": p["id"]},
            )
        ).json()
        r = await c.post("/api/workspaces/default/runs", json={"agent_id": a["id"]})
        assert r.status_code == 200, r.text

        await _wait_for_empty_active(c)
        recent = (await c.get("/api/workspaces/default/runs/recent")).json()
        assert recent
        sid = recent[0]["session_id"]
        rid = recent[0]["run_id"]
        events = observe.read_events("default", sid, rid)
        rs = next(e for e in events if e["kind"] == "run_start")
        meta = rs["meta"]
        assert meta.get("prompt_id") == p["id"]
        assert meta.get("agent_id") == a["id"]
        assert meta.get("prompt_version_id") == p["head_version_id"]


@pytest.mark.anyio
async def test_cancel_run(gate_on, isolated_data_dir):
    """Cancel an active run via API; uses a stalled handle to avoid races."""
    from dashboard.control import RunHandle

    async with _async_client() as c:

        async def _stalled():
            await asyncio.sleep(60)

        task = asyncio.create_task(_stalled())
        handle = RunHandle(
            run_id="rid-stalled",
            workspace="default",
            session_id="sid-x",
            kind="fake",
            task=task,
            started_ns=time.time_ns(),
        )
        # Register on the same loop the handler runs on.
        await api_mod.registry.register(handle)

        active = (await c.get("/api/runs/active")).json()
        assert any(h["run_id"] == "rid-stalled" for h in active)

        r = await c.post("/api/runs/rid-stalled/cancel")
        assert r.status_code == 200
        assert r.json() == {"cancelled": 1, "run_id": "rid-stalled"}

        active2 = (await c.get("/api/runs/active")).json()
        assert not any(h["run_id"] == "rid-stalled" for h in active2)
        assert task.cancelled() or task.done()


def test_cancel_unknown_run_404(gate_on, isolated_data_dir):
    c = TestClient(app)
    r = c.post("/api/runs/does-not-exist/cancel")
    assert r.status_code == 404


@pytest.mark.anyio
async def test_launch_accepts_cli_scenario_names(gate_on, isolated_data_dir):
    """Scenario names align with CLI: perfect / hint / flail. The previous
    names (perfect_solve / use_hint) caused the background task to crash with
    `unknown fake scenario`, so no run JSONL was ever written."""
    async with _async_client() as c:
        launched: list[tuple[str, str, str]] = []
        for scenario in ("perfect", "hint", "flail"):
            r = await c.post(
                "/api/workspaces/default/runs",
                json={"provider": "fake", "fake_scenario": scenario},
            )
            assert r.status_code == 200, f"{scenario}: {r.text}"
            row = r.json()[0]
            launched.append((scenario, row["session_id"], row["run_id"]))
        await _wait_for_empty_active(c)
        # Each scenario must have produced a queryable run on disk.
        for scenario, sid, rid in launched:
            s = await c.get(f"/api/workspaces/default/sessions/{sid}/runs/{rid}/summary")
            assert s.status_code == 200, f"{scenario}: {s.status_code} {s.text}"


@pytest.mark.anyio
async def test_launch_rejects_unknown_scenario_at_boundary(gate_on, isolated_data_dir):
    """Unknown scenario must 400 at the request handler, not crash the
    background task silently."""
    async with _async_client() as c:
        r = await c.post(
            "/api/workspaces/default/runs",
            json={"provider": "fake", "fake_scenario": "bogus"},
        )
        assert r.status_code == 400
        active = (await c.get("/api/runs/active")).json()
        assert active == []


@pytest.mark.anyio
async def test_launch_returned_run_id_matches_disk(gate_on, isolated_data_dir):
    """Contract: run_id returned by POST /runs must be the one written to
    disk and queryable via /summary after the run completes."""
    async with _async_client() as c:
        r = await c.post(
            "/api/workspaces/default/runs",
            json={"provider": "fake", "fake_scenario": "perfect", "fake_seed": 7},
        )
        assert r.status_code == 200, r.text
        out = r.json()
        assert len(out) == 1
        run_id = out[0]["run_id"]
        session_id = out[0]["session_id"]

        await _wait_for_empty_active(c)

        s = await c.get(f"/api/workspaces/default/sessions/{session_id}/runs/{run_id}/summary")
        assert s.status_code == 200, s.text
        assert s.json().get("run_id") == run_id


def test_recent_runs_flat_time_sorted(gate_on, isolated_data_dir):
    """Sanity: /recent flattens sessions and time-sorts."""
    workspace = "default"
    for i, ns in enumerate([1_000, 3_000, 2_000]):
        sid = f"sess-{i}"
        rid = f"run-{i}"
        p = observe.run_path(workspace, sid, rid)
        p.parent.mkdir(parents=True, exist_ok=True)
        (p.parent.parent / "session.meta.json").write_text(
            json.dumps({"started_ns": ns, "meta": {}}), encoding="utf-8"
        )
        p.write_text(
            json.dumps({"ts_ns": ns, "kind": "run_start", "run_id": rid, "meta": {}})
            + "\n"
            + json.dumps({"ts_ns": ns + 1, "kind": "run_end", "status": "abandoned"})
            + "\n"
        )
    c = TestClient(app)
    rows = c.get("/api/workspaces/default/runs/recent?limit=2").json()
    assert len(rows) == 2
    # Newest first.
    assert rows[0]["started_ns"] >= rows[1]["started_ns"]


def test_recent_runs_recovers_unindexed_run_on_read(gate_on, isolated_data_dir):
    """Regression for the post-finally crash gap: if a run's JSONL has
    a terminal event on disk but never made it into `runs.index.json`
    (process died before `_wrapped`'s finally upsert), the next
    `/runs/recent` request must still return it. Drift detection in
    `reconcile_on_startup` rebuilds the index lazily on the read path.
    """
    workspace = "default"
    c = TestClient(app)

    # First run: planted and indexed via the route's reconcile path.
    sid_a = "sess-a"
    rid_a = "run-a"
    pa = observe.run_path(workspace, sid_a, rid_a)
    pa.parent.mkdir(parents=True, exist_ok=True)
    pa.write_text(
        json.dumps({"ts_ns": 1_000, "kind": "run_start", "run_id": rid_a, "meta": {}})
        + "\n"
        + json.dumps({"ts_ns": 1_001, "kind": "run_end", "status": "completed"})
        + "\n"
    )
    rows_first = c.get(f"/api/workspaces/{workspace}/runs/recent?limit=10").json()
    assert {r["run_id"] for r in rows_first} == {rid_a}

    # Second run: simulate the crash window. Its JSONL hits disk with a
    # terminal event, but the index update never ran. No dirty marker —
    # the upsert never even started.
    sid_b = "sess-b"
    rid_b = "run-b"
    pb = observe.run_path(workspace, sid_b, rid_b)
    pb.parent.mkdir(parents=True, exist_ok=True)
    pb.write_text(
        json.dumps({"ts_ns": 2_000, "kind": "run_start", "run_id": rid_b, "meta": {}})
        + "\n"
        + json.dumps({"ts_ns": 2_001, "kind": "run_end", "status": "completed"})
        + "\n"
    )
    # Sanity: the index does NOT contain run-b yet.
    from observe import run_index

    assert rid_b not in run_index.read_index(workspace)
    assert not run_index.is_dirty(workspace)

    # The next /recent must still surface run-b — drift detection
    # rebuilds on the read path.
    rows_after = c.get(f"/api/workspaces/{workspace}/runs/recent?limit=10").json()
    ids = {r["run_id"] for r in rows_after}
    assert ids == {rid_a, rid_b}


@pytest.mark.anyio
async def test_launch_rejects_oversize_sweep(gate_on, isolated_data_dir):
    async with _async_client() as c:
        body = {
            "provider": "fake",
            "fake_scenario": "perfect",
            "axes": {"seed": list(range(65))},
        }
        r = await c.post("/api/workspaces/default/runs", json=body)
        assert r.status_code == 400, r.text
        assert "sweep too large" in r.text.lower() or "cap" in r.text.lower()
        assert api_mod.registry.active() == []


@pytest.mark.anyio
async def test_agent_default_config_applied(gate_on, isolated_data_dir):
    async with _async_client() as c:
        a = (
            await c.post(
                "/api/workspaces/default/agents",
                json={
                    "name": "fake-cfg",
                    "provider": "fake",
                    "default_config": {"max_turns": 3},
                },
            )
        ).json()
        r = await c.post(
            "/api/workspaces/default/runs",
            json={"agent_id": a["id"], "fake_scenario": "flail"},
        )
        assert r.status_code == 200, r.text
        await _wait_for_empty_active(c)
        recent = (await c.get("/api/workspaces/default/runs/recent")).json()
        sid, rid = recent[0]["session_id"], recent[0]["run_id"]
        events = observe.read_events("default", sid, rid)
        # max_turns enforced => at most 3 model_turn_start events.
        n_turns = sum(1 for e in events if e["kind"] == "model_turn_start")
        assert n_turns <= 3


@pytest.mark.anyio
async def test_launch_spec_override_beats_default_config(gate_on, isolated_data_dir):
    async with _async_client() as c:
        a = (
            await c.post(
                "/api/workspaces/default/agents",
                json={"name": "fake-x", "provider": "fake", "default_config": {"max_turns": 3}},
            )
        ).json()
        r = await c.post(
            "/api/workspaces/default/runs",
            json={
                "agent_id": a["id"],
                "fake_scenario": "flail",
                "config_override": {"max_turns": 5},
            },
        )
        assert r.status_code == 200
        await _wait_for_empty_active(c)
        recent = (await c.get("/api/workspaces/default/runs/recent")).json()
        sid, rid = recent[0]["session_id"], recent[0]["run_id"]
        events = observe.read_events("default", sid, rid)
        n_turns = sum(1 for e in events if e["kind"] == "model_turn_start")
        # flail scenario quits at turn 2; with max_turns=5 we see all of them
        # (i.e. we should see at most 5 and definitely more than 3 isn't possible
        # because flail quits — but the cap must allow >3). Assert cap was lifted.
        assert n_turns <= 5
        # Effective cap of 3 would have shown exactly 3; flail emits 2 turns then
        # an empty-call turn => 3 total. With cap=5, scenario still ends at 3 due
        # to scenario logic. Validate via run_start.meta is impossible (we don't
        # write it). Use a different assertion: with cap=5 the run should not
        # end with status="max_turns" while cap=3 might.
        run_end = next(e for e in events if e["kind"] == "run_end")
        assert run_end["status"] != "max_turns"


@pytest.mark.anyio
async def test_launch_combo_overrides_beat_spec_override(gate_on, isolated_data_dir):
    async with _async_client() as c:
        r = await c.post(
            "/api/workspaces/default/runs",
            json={
                "provider": "fake",
                "fake_scenario": "flail",
                "config_override": {"max_turns": 5},
                "axes": {"max_turns": [2, 4]},
            },
        )
        assert r.status_code == 200, r.text
        rows = r.json()
        assert len(rows) == 2
        await _wait_for_empty_active(c)
        # Pull the run JSONLs and check model_turn_start counts reflect [2,4],
        # not 5.
        turn_counts = []
        for row in rows:
            events = observe.read_events("default", row["session_id"], row["run_id"])
            turn_counts.append(sum(1 for e in events if e["kind"] == "model_turn_start"))
        assert max(turn_counts) <= 4
        assert any(c <= 2 for c in turn_counts)


def test_unknown_tool_set_rejects_400(gate_on, isolated_data_dir):
    c = TestClient(app)
    a = c.post(
        "/api/workspaces/default/agents",
        json={"name": "weird", "provider": "fake", "tool_set": "definitely-not-cube"},
    ).json()
    r = c.post("/api/workspaces/default/runs", json={"agent_id": a["id"]})
    assert r.status_code == 400
    assert "tool_set" in r.text.lower()


@pytest.mark.anyio
async def test_launch_openai_provider_dispatches_to_runner(gate_on, isolated_data_dir, monkeypatch):
    """Mock OpenAIProvider; ensure Runner.run is awaited and run JSONL has provider=openai."""
    from harness.providers.openai import OpenAIProvider

    # The synchronous launch validator now refuses an openai launch if
    # OPENAI_API_KEY is missing from the dashboard env (so the wizard
    # 400s instead of returning a dead run id). The mocked
    # OpenAIProvider.__init__ below doesn't actually need a key, but the
    # validator runs before any mocking has a chance to matter — set a
    # dummy here so this happy-path test still exercises the openai
    # branch end-to-end.
    monkeypatch.setenv("OPENAI_API_KEY", "test-dummy-key-not-used")

    async def _fake_query(self, system, messages, tools):
        from harness.providers import ProviderResponse

        return ProviderResponse(
            text="done",
            tool_calls=[],
            stop_reason="end_turn",
            in_tokens=1,
            out_tokens=1,
            thinking="",
        )

    monkeypatch.setattr(OpenAIProvider, "query", _fake_query)
    monkeypatch.setattr(
        OpenAIProvider,
        "__init__",
        lambda self, model, client=None, max_tokens=512: (
            setattr(self, "model", model) or setattr(self, "_max_tokens", max_tokens)
        ),
    )

    async with _async_client() as c:
        r = await c.post(
            "/api/workspaces/default/runs",
            json={"provider": "openai", "model": "gpt-4o-mini"},
        )
        assert r.status_code == 200, r.text
        await _wait_for_empty_active(c)
        recent = (await c.get("/api/workspaces/default/runs/recent")).json()
        sid, rid = recent[0]["session_id"], recent[0]["run_id"]
        events = observe.read_events("default", sid, rid)
        rs = next(e for e in events if e["kind"] == "run_start")
        assert rs["meta"].get("provider") == "openai"


def test_launch_rejects_anthropic(gate_on, isolated_data_dir):
    c = TestClient(app)
    r = c.post(
        "/api/workspaces/default/runs",
        json={"provider": "anthropic", "model": "claude-opus-4-7"},
    )
    assert r.status_code == 400
    assert "claude_code" in r.text.lower()


def test_unknown_prompt_version_id_rejects_400(gate_on, isolated_data_dir):
    c = TestClient(app)
    p = c.post(
        "/api/workspaces/default/prompts",
        json={"name": "p", "body": "hi"},
    ).json()
    r = c.post(
        "/api/workspaces/default/runs",
        json={
            "provider": "fake",
            "prompt_id": p["id"],
            "prompt_version_id": "does-not-exist",
        },
    )
    assert r.status_code == 400
    assert "version" in r.text.lower()


@pytest.mark.anyio
async def test_cancel_endpoint_terminates_descendants(gate_on, isolated_data_dir):
    from dashboard.control import RunHandle

    async def _stalled():
        await asyncio.sleep(60)

    parent_task = asyncio.create_task(_stalled())
    parent = RunHandle(
        run_id="parent-1",
        workspace="default",
        session_id="s-p",
        kind="fake",
        task=parent_task,
        started_ns=time.time_ns(),
    )
    await api_mod.registry.register(parent)
    child_handles = []
    for i in range(3):
        t = asyncio.create_task(_stalled())
        h = RunHandle(
            run_id=f"child-{i}",
            workspace="default",
            session_id=f"s-c{i}",
            kind="fake",
            task=t,
            parent_run_id="parent-1",
            started_ns=time.time_ns(),
        )
        await api_mod.registry.register(h)
        child_handles.append(h)

    async with _async_client() as c:
        r = await c.post("/api/runs/parent-1/cancel")
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["cancelled"] == 4
    assert parent_task.cancelled() or parent_task.done()
    for h in child_handles:
        assert h.task.cancelled() or h.task.done()


@pytest.mark.anyio
async def test_cancel_terminal_parent_with_active_children_still_cancels_children(
    gate_on, isolated_data_dir
):
    """Parent already finished; children still active → cancel returns 200, kids stop."""
    from dashboard.control import RunHandle

    async def _stalled():
        await asyncio.sleep(60)

    children = []
    for i in range(2):
        t = asyncio.create_task(_stalled())
        h = RunHandle(
            run_id=f"orphan-{i}",
            workspace="default",
            session_id=f"so-{i}",
            kind="fake",
            task=t,
            parent_run_id="terminal-parent",
            started_ns=time.time_ns(),
        )
        await api_mod.registry.register(h)
        children.append(h)

    async with _async_client() as c:
        r = await c.post("/api/runs/terminal-parent/cancel")
        assert r.status_code == 200, r.text
        assert r.json()["cancelled"] == 2
    for h in children:
        assert h.task.cancelled() or h.task.done()


# ---- Workspace + env fingerprint + notes integration -----------------------


@pytest.mark.anyio
async def test_workspace_create_and_run_env_meta(gate_on, isolated_data_dir):
    """POST workspace, prompt, agent, run; assert run_start.meta.env populated
    and meta.workspace_id matches."""
    async with _async_client() as c:
        rw = await c.post("/api/workspaces", json={"id": "ws1", "name": "WS1"})
        assert rw.status_code == 200, rw.text
        assert rw.json()["id"] == "ws1"

        await c.post("/api/workspaces/ws1/prompts", json={"name": "p", "body": "solve"})
        await c.post(
            "/api/workspaces/ws1/agents",
            json={"name": "a", "provider": "fake"},
        )
        r = await c.post(
            "/api/workspaces/ws1/runs",
            json={"provider": "fake", "fake_scenario": "perfect", "fake_seed": 1},
        )
        assert r.status_code == 200, r.text
        out = r.json()[0]
        assert out["workspace"] == "ws1"

        await _wait_for_empty_active(c)
        events = observe.read_events("ws1", out["session_id"], out["run_id"])
        rs = next(e for e in events if e["kind"] == "run_start")
        meta = rs["meta"]
        assert "env" in meta
        assert "harness_git_sha" in meta["env"]
        assert "models_yaml_sha" in meta["env"]
        assert meta.get("workspace_id") == "ws1"


def test_run_notes_round_trip(gate_on, isolated_data_dir):
    """PUT then GET notes for an existing run; sidecar appears on disk."""
    workspace = "default"
    sid = "1700000000-sess01"
    rid = "1700000000-run001"
    p = observe.run_path(workspace, sid, rid)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        json.dumps({"ts_ns": 1, "kind": "run_start", "run_id": rid, "meta": {}})
        + "\n"
        + json.dumps({"ts_ns": 2, "kind": "run_end", "status": "abandoned"})
        + "\n"
    )

    c = TestClient(app)
    base = f"/api/workspaces/{workspace}/sessions/{sid}/runs/{rid}/notes"
    g = c.get(base)
    assert g.status_code == 200
    assert g.json()["label"] == ""

    body = {"label": "interesting", "tags": ["regression"], "comments": []}
    r = c.put(base, json=body)
    assert r.status_code == 200, r.text
    assert r.json()["label"] == "interesting"
    assert r.json()["tags"] == ["regression"]

    sidecar = p.with_suffix(".notes.json")
    assert sidecar.exists()

    g2 = c.get(base).json()
    assert g2["label"] == "interesting"
    assert g2["tags"] == ["regression"]


def test_run_notes_404_for_missing_run(gate_on, isolated_data_dir):
    c = TestClient(app)
    r = c.put(
        "/api/workspaces/default/sessions/sess-x/runs/no-such-run/notes",
        json={"label": "x", "tags": []},
    )
    assert r.status_code == 404


def test_workspace_bad_id_400(gate_on, isolated_data_dir):
    c = TestClient(app)
    r = c.post("/api/workspaces", json={"id": "../escape", "name": "x"})
    assert r.status_code == 400
    r2 = c.get("/api/workspaces/.hidden")
    assert r2.status_code == 400
    r3 = c.get("/api/workspaces/ok/agents")
    # ok is a valid slug, list returns empty (workspace dir auto-created)
    assert r3.status_code == 200


def test_run_notes_bad_run_id_400(gate_on, isolated_data_dir):
    c = TestClient(app)
    r = c.get("/api/workspaces/default/sessions/s/runs/..bad/notes")
    assert r.status_code == 400
    r2 = c.put(
        "/api/workspaces/default/sessions/s/runs/..bad/notes",
        json={"label": "x"},
    )
    assert r2.status_code == 400


@pytest.mark.anyio
async def test_delete_active_run_returns_409_not_unlink(gate_on, isolated_data_dir):
    """Regression: deleting a run while its task is still in the registry
    must return 409, not 200. Pre-fix the endpoint unlinked the JSONL
    unconditionally, and Run.log() opens with O_CREAT on each event so the
    next model/tool/end event recreated the path with the earlier event
    stream gone — silent data loss.

    Drive this directly through the registry with a stalled task so the
    race is deterministic (a real fake run finishes before any HTTP DELETE
    can land, which is why the e2e suite can't cover this path).
    """
    from dashboard.control import RunHandle

    async def _stalled():
        await asyncio.sleep(60)

    task = asyncio.create_task(_stalled())
    try:
        # The endpoint reads the JSONL path before checking the registry,
        # so the file has to exist for us to reach the 409 branch (a
        # missing file short-circuits to 404 first).
        run = observe.start_run(
            workspace="default",
            session_id="s-live",
            run_id="r-live",
            meta={"provider": "fake"},
        )
        handle = RunHandle(
            run_id=run.run_id,
            workspace=run.workspace,
            session_id=run.session_id,
            kind="fake",
            task=task,
            started_ns=time.time_ns(),
        )
        await api_mod.registry.register(handle)

        async with _async_client() as c:
            r = await c.delete(
                f"/api/workspaces/{run.workspace}/sessions/{run.session_id}/runs/{run.run_id}"
            )
            assert r.status_code == 409, r.text
            assert "active" in r.text.lower()

        # The JSONL must still be on disk — if it isn't, the guard didn't
        # actually short-circuit and we silently deleted the live run.
        from observe import run_path

        assert run_path(run.workspace, run.session_id, run.run_id).exists()

        # Once unregistered, DELETE succeeds.
        await api_mod.registry.unregister(run.run_id)
        async with _async_client() as c:
            r = await c.delete(
                f"/api/workspaces/{run.workspace}/sessions/{run.session_id}/runs/{run.run_id}"
            )
            assert r.status_code == 200, r.text
    finally:
        task.cancel()
        try:
            await task
        except (asyncio.CancelledError, Exception):  # noqa: BLE001
            pass
