import json

import observe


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
