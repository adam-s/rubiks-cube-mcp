import json

import observe


def test_start_log_end_lifecycle(isolated_data_dir):
    run = observe.start_run(meta={"x": 1}, scramble="R U")
    run.log("tool_call", tool="apply_moves", args={"moves": "R"}, result_state="U" * 54)
    run.log("tool_call", tool="apply_moves", args={"moves": "U"}, result_state="U" * 54)
    run.end(status="solved")

    lines = [json.loads(line) for line in run.path.read_text().splitlines()]
    assert len(lines) == 4
    assert lines[0]["kind"] == "run_start"
    assert lines[0]["scramble"] == "R U"
    # env fingerprint is injected into run_start.meta.env
    assert "env" in lines[0]["meta"]
    assert "harness_git_sha" in lines[0]["meta"]["env"]
    assert lines[1]["kind"] == "tool_call"
    assert lines[-1]["kind"] == "run_end"
    assert lines[-1]["status"] == "solved"


def test_explicit_session(isolated_data_dir):
    sid = observe.start_session(workspace="myws", meta={"agent": "x"})
    run = observe.start_run(session_id=sid, workspace="myws")
    run.end(status="abandoned")
    runs = observe.list_runs("myws", sid)
    assert len(runs) == 1
    assert runs[0]["run_id"] == run.run_id


def test_run_from_env(isolated_data_dir, monkeypatch):
    run = observe.start_run(workspace="demo")
    for k, v in run.env().items():
        monkeypatch.setenv(k, v)
    rehydrated = observe.Run.from_env()
    assert rehydrated == run

    monkeypatch.delenv("RUBIKS_RUN_ID")
    assert observe.Run.from_env() is None


def test_reader_lists(isolated_data_dir):
    sid = observe.start_session(workspace="default")
    run = observe.start_run(session_id=sid)
    run.log("tool_call", tool="reset", args={}, result_state="U" * 54)
    run.end(status="solved")

    assert "default" in observe.list_workspaces()
    assert any(s["session_id"] == sid for s in observe.list_sessions("default"))
    events = observe.read_events("default", sid, run.run_id)
    assert events[0]["kind"] == "run_start"
    assert events[-1]["kind"] == "run_end"
