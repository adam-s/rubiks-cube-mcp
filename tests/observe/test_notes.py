from pathlib import Path

import pytest

from observe.notes import (
    Comment,
    RunNotes,
    StaleNotes,
    append_comment,
    delete_comment,
    empty_notes,
    notes_path,
    read_notes,
    write_notes,
    write_notes_scalars,
)
from observe.workspaces import WorkspaceStore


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


def test_corrupted_file_renamed_to_bad_sidecar(tmp_path):
    """Corrupt sidecars get renamed so the next write_notes won't clobber
    evidence. Regression for finding #9."""
    p = tmp_path / "abc.notes.json"
    p.write_text("{not valid json", encoding="utf-8")
    n = read_notes(p, run_id="abc")
    assert n == empty_notes("abc")
    # Original is gone; a `.bad-<ts>` sibling preserves the corrupt bytes.
    assert not p.exists()
    siblings = list(tmp_path.glob("abc.notes.json.bad-*"))
    assert len(siblings) == 1
    assert siblings[0].read_text("utf-8") == "{not valid json"


# ---- Phase 1: scalar PUT + comment append/delete with workspace lock ----


@pytest.fixture
def notes_in_workspace():
    """Write notes into a real workspace path so the workspace lock has
    somewhere to live."""
    from observe.paths import session_dir
    from observe.workspaces import Workspace

    WorkspaceStore().put(Workspace(id="ws", name="ws"))
    sd = session_dir("ws", "sess")
    run_jsonl = sd / "runs" / "run-1.jsonl"
    run_jsonl.parent.mkdir(parents=True, exist_ok=True)
    run_jsonl.touch()
    return notes_path(run_jsonl)


def test_scalar_put_round_trip(notes_in_workspace):
    p = notes_in_workspace
    n = write_notes_scalars(
        p, workspace="ws", run_id="run-1", label="hello", tags=["a", "b"], score=0.5
    )
    assert n.label == "hello"
    assert n.tags == ["a", "b"]
    assert n.score == 0.5
    assert n.updated_ns > 0
    assert n.comments == []


def test_scalar_put_preserves_existing_comments(notes_in_workspace):
    p = notes_in_workspace
    # Seed a comment via the legacy unconditional writer.
    write_notes(
        p, RunNotes(run_id="run-1", comments=[Comment(ts_ns=1, author="a", body="hi")])
    )
    n = write_notes_scalars(
        p, workspace="ws", run_id="run-1", label="L", tags=[], score=None
    )
    # Scalar PUT only touches label/tags/score. Comments survive.
    assert n.label == "L"
    assert len(n.comments) == 1
    assert n.comments[0].body == "hi"


def test_scalar_put_stale_etag_raises(notes_in_workspace):
    p = notes_in_workspace
    first = write_notes_scalars(
        p, workspace="ws", run_id="run-1", label="v1", tags=[], score=None
    )
    # Second PUT with stale ETag → StaleNotes.
    with pytest.raises(StaleNotes) as exc:
        write_notes_scalars(
            p,
            workspace="ws",
            run_id="run-1",
            label="v2",
            tags=[],
            score=None,
            expected_updated_ns=first.updated_ns - 1,
        )
    assert exc.value.current_updated_ns == first.updated_ns
    # File is unchanged.
    again = read_notes(p, run_id="run-1")
    assert again.label == "v1"


def test_scalar_put_current_etag_succeeds(notes_in_workspace):
    p = notes_in_workspace
    first = write_notes_scalars(
        p, workspace="ws", run_id="run-1", label="v1", tags=[], score=None
    )
    second = write_notes_scalars(
        p,
        workspace="ws",
        run_id="run-1",
        label="v2",
        tags=[],
        score=None,
        expected_updated_ns=first.updated_ns,
    )
    assert second.label == "v2"
    assert second.updated_ns >= first.updated_ns


def test_append_comment_unconditional(notes_in_workspace):
    p = notes_in_workspace
    n = append_comment(
        p, workspace="ws", run_id="run-1", comment=Comment(ts_ns=1, author="u", body="a")
    )
    assert len(n.comments) == 1
    n = append_comment(
        p, workspace="ws", run_id="run-1", comment=Comment(ts_ns=2, author="u", body="b")
    )
    assert len(n.comments) == 2
    bodies = [c.body for c in n.comments]
    assert bodies == ["a", "b"]


def test_delete_comment_by_ts(notes_in_workspace):
    p = notes_in_workspace
    append_comment(
        p, workspace="ws", run_id="run-1", comment=Comment(ts_ns=1, author="u", body="x")
    )
    append_comment(
        p, workspace="ws", run_id="run-1", comment=Comment(ts_ns=2, author="u", body="y")
    )
    n = delete_comment(p, workspace="ws", run_id="run-1", ts_ns=1)
    assert len(n.comments) == 1
    assert n.comments[0].body == "y"


def test_concurrent_comment_appends_both_land(notes_in_workspace):
    """Two threads each append several comments. With the lock, every
    append survives — the per-comment endpoint is the design fix for the
    full-document last-writer-wins problem."""
    import threading

    p = notes_in_workspace
    barrier = threading.Barrier(2)
    errors: list[BaseException] = []
    APPENDS_PER_THREAD = 6

    def worker(tag: str, base_ts: int) -> None:
        try:
            barrier.wait()
            for i in range(APPENDS_PER_THREAD):
                append_comment(
                    p,
                    workspace="ws",
                    run_id="run-1",
                    comment=Comment(ts_ns=base_ts + i, author=tag, body=f"{tag}-{i}"),
                )
        except BaseException as e:  # noqa: BLE001
            errors.append(e)

    t1 = threading.Thread(target=worker, args=("A", 1_000))
    t2 = threading.Thread(target=worker, args=("B", 2_000))
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    assert not errors, errors

    final = read_notes(p, run_id="run-1")
    assert len(final.comments) == 2 * APPENDS_PER_THREAD
    authors = sorted(c.author for c in final.comments)
    assert authors.count("A") == APPENDS_PER_THREAD
    assert authors.count("B") == APPENDS_PER_THREAD
