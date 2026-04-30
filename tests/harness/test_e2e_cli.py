import json
import os
import subprocess
import sys
from pathlib import Path

from cube import SOLVED


def test_cli_perfect_run_produces_jsonl(isolated_data_dir: Path):
    env = os.environ.copy()
    env["RUBIKS_DATA_DIR"] = str(isolated_data_dir)
    env.pop("XDG_DATA_HOME", None)
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "harness",
            "--scenario",
            "perfect",
            "--runs",
            "1",
            "--budget",
            "0.05",
            "--seed",
            "42",
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert "status=solved" in proc.stdout
    assert "Total spent (in-process): $0.0000" in proc.stdout

    jsonls = list(isolated_data_dir.rglob("*.jsonl"))
    assert jsonls, f"no JSONL produced; stdout={proc.stdout}\nstderr={proc.stderr}"

    # Verify JSONL content matches the run, not just that a file exists.
    run_jsonls = [p for p in jsonls if p.name != "debug.jsonl"]
    assert run_jsonls, f"no run JSONL; only debug? {jsonls}"
    events = [
        json.loads(line)
        for p in run_jsonls
        for line in p.read_text().splitlines()
        if line.strip()
    ]
    assert events, "JSONL files were empty"
    assert events[0]["kind"] == "run_start"
    assert events[-1]["kind"] == "run_end"
    ts = [e["ts_ns"] for e in events]
    assert ts == sorted(ts), "ts_ns not monotone"
    tool_calls = [e for e in events if e["kind"] == "tool_call"]
    assert any(e.get("tool") == "apply_moves" for e in tool_calls)
    run_end = events[-1]
    assert run_end.get("status") == "solved"
    assert run_end.get("is_solved") is True
    assert run_end.get("final_facelet") == SOLVED.facelet
