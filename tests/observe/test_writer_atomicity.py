"""Big-thinking lines must be truncated and remain a single JSONL record."""

from __future__ import annotations

import json

import observe
from observe.writer import _MAX_THINKING_BYTES


def test_thinking_truncated_to_one_line(isolated_data_dir):
    run = observe.start_run()
    huge = "x" * 200_000
    run.log("model_response", turn=1, text="", thinking=huge)
    run.end(status="abandoned")

    raw = run.path.read_bytes()
    # No \n inside any record other than the trailing line separator.
    lines = raw.split(b"\n")
    assert lines[-1] == b""  # file ends with newline
    parsed = [json.loads(line) for line in lines[:-1]]
    mr = next(e for e in parsed if e["kind"] == "model_response")
    # Truncation marker present and length bounded.
    assert "truncated" in mr["thinking"]
    assert len(mr["thinking"].encode("utf-8")) <= _MAX_THINKING_BYTES + 64
    # The serialized line itself must not contain a stray \n inside.
    mr_line = next(line for line in lines[:-1] if b'"model_response"' in line)
    assert mr_line.count(b"\n") == 0


def test_start_run_explicit_id_rejects_existing_file(isolated_data_dir):
    import pytest

    run = observe.start_run(run_id="fixed-id-001")
    run.end(status="solved")
    with pytest.raises(FileExistsError):
        observe.start_run(
            session_id=run.session_id, workspace=run.workspace, run_id="fixed-id-001"
        )
