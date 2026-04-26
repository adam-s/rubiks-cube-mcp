import os
import subprocess
import sys
from pathlib import Path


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
    # JSONL files appeared under the data dir.
    jsonls = list(isolated_data_dir.rglob("*.jsonl"))
    assert jsonls, f"no JSONL produced; stdout={proc.stdout}\nstderr={proc.stderr}"
