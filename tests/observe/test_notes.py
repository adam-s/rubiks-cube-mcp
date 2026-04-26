from pathlib import Path

from observe.notes import (
    Comment,
    RunNotes,
    empty_notes,
    notes_path,
    read_notes,
    write_notes,
)


def test_notes_path_swaps_extension(tmp_path):
    jsonl = tmp_path / "abc.jsonl"
    assert notes_path(jsonl) == tmp_path / "abc.notes.json"


def test_absent_file_returns_empty(tmp_path):
    p = tmp_path / "abc.notes.json"
    n = read_notes(p, run_id="abc")
    assert n == empty_notes("abc")
    assert n.run_id == "abc"
    assert n.tags == []
    assert n.score is None


def test_round_trip(tmp_path):
    p = tmp_path / "abc.notes.json"
    notes = RunNotes(
        run_id="abc",
        label="interesting failure",
        tags=["regression"],
        score=0.75,
        comments=[Comment(ts_ns=1, author="user", body="hmm")],
    )
    written = write_notes(p, notes)
    assert written.updated_ns > 0
    again = read_notes(p, run_id="abc")
    assert again.label == "interesting failure"
    assert again.tags == ["regression"]
    assert again.score == 0.75
    assert again.comments == [Comment(ts_ns=1, author="user", body="hmm")]
    assert again.updated_ns == written.updated_ns


def test_write_is_atomic_no_tmp_left(tmp_path):
    p = tmp_path / "abc.notes.json"
    write_notes(p, RunNotes(run_id="abc", label="x"))
    leftovers = [f.name for f in tmp_path.iterdir() if f.name.endswith(".tmp")]
    assert leftovers == []


def test_corrupted_file_returns_empty(tmp_path):
    p = tmp_path / "abc.notes.json"
    p.write_text("{not valid json", encoding="utf-8")
    n = read_notes(p, run_id="abc")
    assert n == empty_notes("abc")
