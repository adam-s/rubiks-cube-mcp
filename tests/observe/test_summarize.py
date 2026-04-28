import json
import time

import observe
from observe.reader import _SIDECAR_DURABILITY_S, summary_sidecar_path


def test_summarize_run_aggregates_events(isolated_data_dir):
    sid = observe.start_session(workspace="demo", meta={"model": "gpt-4o-mini"})
    run = observe.start_run(
        session_id=sid,
        workspace="demo",
        meta={"model": "gpt-4o-mini", "provider": "openai"},
        scramble="R U",
    )
    run.log("tool_call", tool="scramble", result_state="U" * 54, latency_ms=2, ok=True)
    run.log("tool_call", tool="apply_moves", result_state="X" * 54, latency_ms=3, ok=True)
    run.log("model_turn_start", turn=2)
    run.log(
        "model_response",
        turn=2,
        stop_reason="tool_use",
        in_tokens=100,
        out_tokens=50,
        cost_delta_usd=0.0001,
        tool_call_count=1,
        latency_ms=120,
    )
    run.log("tool_call", tool="apply_moves", result_state="Y" * 54, latency_ms=2, ok=False)
    run.end(status="solved", final_facelet="Z" * 54, is_solved=True)

    s = observe.summarize_run("demo", sid, run.run_id)
    assert s["status"] == "solved"
    assert s["is_solved"] is True
    assert s["final_facelet"] == "Z" * 54
    assert s["turns"] == 2
    assert s["tokens_in"] == 100
    assert s["tokens_out"] == 50
    assert abs(s["cost_usd"] - 0.0001) < 1e-9
    assert s["tool_call_count"] == 3
    assert s["tool_call_errors"] == 1
    assert s["model"] == "gpt-4o-mini"
    assert s["provider"] == "openai"
    assert s["duration_ms"] is not None and s["duration_ms"] >= 0


def test_summarize_run_missing_run_raises(isolated_data_dir):
    import pytest

    with pytest.raises(FileNotFoundError):
        observe.summarize_run("nope", "no-sess", "no-run")


def test_summarize_falls_back_to_last_tool_state(isolated_data_dir):
    sid = observe.start_session(workspace="demo")
    run = observe.start_run(session_id=sid, workspace="demo")
    fac = "U" * 9 + "R" * 9 + "F" * 9 + "D" * 9 + "L" * 9 + "B" * 9
    run.log("tool_call", tool="apply_moves", result_state=fac)
    run.end(status="abandoned")
    last = json.loads(run.path.read_text().splitlines()[-1])
    assert last["kind"] == "run_end" and "final_facelet" not in last

    s = observe.summarize_run("demo", sid, run.run_id)
    assert s["final_facelet"] == fac


def test_summarize_writes_sidecar_for_terminal_durable_run(isolated_data_dir):
    """Phase 3: a terminal run whose JSONL is older than the durability
    threshold gets its summary cached as a `<run_id>.summary.json`
    sidecar. The next call returns the sidecar without replaying."""
    sid = observe.start_session(workspace="demo")
    run = observe.start_run(session_id=sid, workspace="demo")
    run.log("tool_call", tool="apply_moves", result_state="U" * 54)
    run.end(status="solved", final_facelet="Z" * 54, is_solved=True)
    p = observe.run_path("demo", sid, run.run_id)
    sidecar = summary_sidecar_path(p)
    assert not sidecar.exists()
    # Backdate the JSONL mtime past the durability window so the sidecar
    # writer accepts it.
    import os

    past = time.time() - _SIDECAR_DURABILITY_S - 1.0
    os.utime(p, (past, past))
    s1 = observe.summarize_run("demo", sid, run.run_id)
    assert sidecar.exists()
    # Second call returns the sidecar verbatim.
    s2 = observe.summarize_run("demo", sid, run.run_id)
    assert s1 == s2


def test_summarize_skips_sidecar_for_active_run(isolated_data_dir):
    sid = observe.start_session(workspace="demo")
    run = observe.start_run(session_id=sid, workspace="demo")
    run.log("tool_call", tool="apply_moves")
    # No `run_end` → not terminal. Even with stale mtime, no sidecar.
    p = observe.run_path("demo", sid, run.run_id)
    sidecar = summary_sidecar_path(p)
    import os

    past = time.time() - _SIDECAR_DURABILITY_S - 1.0
    os.utime(p, (past, past))
    observe.summarize_run("demo", sid, run.run_id)
    assert not sidecar.exists()


def test_summarize_skips_sidecar_for_recent_writer(isolated_data_dir):
    sid = observe.start_session(workspace="demo")
    run = observe.start_run(session_id=sid, workspace="demo")
    run.end(status="completed")
    p = observe.run_path("demo", sid, run.run_id)
    sidecar = summary_sidecar_path(p)
    # Don't backdate — mtime is now-ish, durability window not satisfied.
    observe.summarize_run("demo", sid, run.run_id)
    assert not sidecar.exists()


def test_summarize_replays_when_sidecar_built_from_mtime_diverges(isolated_data_dir):
    """Mutation regression: a sidecar whose `built_from_mtime` no longer
    matches the JSONL's current mtime must be ignored. The mtime check
    in `_read_sidecar`/`summarize_run` is the cache-invalidation guard;
    a mutation that drops it would silently return stale summaries
    forever after a JSONL rewrite (dev tooling, manual edits, future
    edits to a re-opened run).
    """
    import json
    import os

    sid = observe.start_session(workspace="demo")
    run = observe.start_run(session_id=sid, workspace="demo")
    run.end(status="completed", final_facelet="A" * 54, is_solved=True)
    p = observe.run_path("demo", sid, run.run_id)
    sidecar = summary_sidecar_path(p)

    # Backdate mtime past the durability window so the first summarize
    # writes the sidecar.
    past = time.time() - _SIDECAR_DURABILITY_S - 1.0
    os.utime(p, (past, past))
    first = observe.summarize_run("demo", sid, run.run_id)
    assert sidecar.exists()
    assert first["status"] == "completed"

    # Hand-corrupt the sidecar so the cached value would be obviously wrong
    # if it were trusted. `built_from_mtime` still matches the current JSONL
    # mtime — that's why the cache hit happens at all.
    poisoned = {
        "summary": {**first, "status": "STALE_FROM_CACHE"},
        "built_from_mtime": past,
    }
    sidecar.write_text(json.dumps(poisoned), encoding="utf-8")
    # Sanity: a fetch right now hits the poisoned cache (mtime matches).
    assert observe.summarize_run("demo", sid, run.run_id)["status"] == "STALE_FROM_CACHE"

    # Now nudge the JSONL's mtime forward, still past the durability
    # window so the writer can rebuild the sidecar. The cache must be
    # invalidated by the mtime mismatch and the result must reflect the
    # actual JSONL contents.
    bumped = past + 10.0
    os.utime(p, (bumped, bumped))
    after = observe.summarize_run("demo", sid, run.run_id)
    assert after["status"] == "completed"
    assert after["status"] != "STALE_FROM_CACHE"
