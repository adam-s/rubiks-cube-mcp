"""Run notes sidecar.

Lives next to the run JSONL as `<run_id>.notes.json`. Mutable; written by
the user via the dashboard, or by future critic agents. Absent file = no
notes (UI treats both equivalently).

Concurrency model (Phase 1): mutations go through helpers that take the
per-workspace write lock from `observe.locks`. Two semantics, per the
refactor's CC-2:

- **Scalar PUT** (`write_notes_scalars`): replaces label/score
  atomically. Optional `expected_updated_ns` enforces optimistic
  concurrency — caller passes the ETag they last saw; mismatch raises
  `StaleNotes` so the API can return 412.
- **Comment APPEND/DELETE** (`append_comment`, `delete_comment`):
  comments cannot tolerate full-document last-writer-wins, so they get
  their own atomic operations. Append is unconditional (always succeeds);
  delete is identified by `ts_ns`.

The legacy `write_notes(path, notes)` function is kept for migration and
test paths that don't run inside a workspace context — it does NOT take
the lock.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from observe._io import atomic_write_json
from observe.locks import workspace_write_lock


class StaleNotes(Exception):
    """Raised when a scalar PUT's `expected_updated_ns` does not match the
    current sidecar `updated_ns`. The caller (API layer) re-fetches and
    re-merges, then retries — surfaced as HTTP 412 Precondition Failed.
    """

    def __init__(self, current_updated_ns: int, expected: int) -> None:
        super().__init__(
            f"stale notes: expected updated_ns={expected}, current={current_updated_ns}"
        )
        self.current_updated_ns = current_updated_ns
        self.expected = expected


@dataclass(frozen=True)
class Comment:
    ts_ns: int
    author: str
    body: str


@dataclass(frozen=True)
class RunNotes:
    run_id: str
    label: str = ""
    score: float | None = None
    comments: list[Comment] = field(default_factory=list)
    updated_ns: int = 0


def notes_path(run_jsonl: Path) -> Path:
    """Given the run's .jsonl path, return its sidecar .notes.json path."""
    return run_jsonl.with_suffix(".notes.json")


def empty_notes(run_id: str) -> RunNotes:
    return RunNotes(run_id=run_id)


def read_notes(path: Path, *, run_id: str) -> RunNotes:
    if not path.exists():
        return empty_notes(run_id)
    try:
        doc = json.loads(path.read_text("utf-8"))
    except json.JSONDecodeError:
        # Preserve the corrupt sidecar as evidence so the next write_notes
        # doesn't silently overwrite it. Best-effort: a rename failure is
        # not worth blocking the read for.
        try:
            backup = path.with_name(f"{path.name}.bad-{int(time.time())}")
            os.replace(path, backup)
        except OSError:
            pass
        return empty_notes(run_id)
    comments = [Comment(**c) for c in doc.get("comments", [])]
    return RunNotes(
        run_id=doc.get("run_id", run_id),
        label=doc.get("label", ""),
        score=doc.get("score"),
        comments=comments,
        updated_ns=int(doc.get("updated_ns", 0)),
    )


def _write_unlocked(path: Path, notes: RunNotes) -> RunNotes:
    """Atomic write of `notes`. Caller is responsible for serialization."""
    updated = RunNotes(
        run_id=notes.run_id,
        label=notes.label,
        score=notes.score,
        comments=list(notes.comments),
        updated_ns=time.time_ns(),
    )
    atomic_write_json(path, asdict(updated))
    return updated


def write_notes(path: Path, notes: RunNotes) -> RunNotes:
    """Legacy unconditional write. No lock; used by tests and the migration
    path that doesn't run inside a workspace context. Production code paths
    use `write_notes_scalars` / `append_comment` / `delete_comment`.
    """
    return _write_unlocked(path, notes)


def write_notes_scalars(
    path: Path,
    *,
    workspace: str,
    run_id: str,
    label: str,
    score: float | None,
    expected_updated_ns: int | None = None,
) -> RunNotes:
    """Replace the scalar fields (label/score) atomically.

    `comments` are preserved as-is from the on-disk file. `expected_updated_ns`
    enforces optimistic concurrency — pass the ETag the client sent; mismatch
    raises `StaleNotes`. Pass `None` to skip the check (e.g. first write).

    For partial updates ("change just the label, leave score alone"),
    use `patch_notes_scalars` instead — this helper writes whatever
    you pass for both fields, including `score=None` to wipe.
    """
    with workspace_write_lock(workspace):
        current = read_notes(path, run_id=run_id)
        if expected_updated_ns is not None and expected_updated_ns != current.updated_ns:
            raise StaleNotes(current_updated_ns=current.updated_ns, expected=expected_updated_ns)
        merged = RunNotes(
            run_id=run_id,
            label=label,
            score=score,
            comments=list(current.comments),
        )
        return _write_unlocked(path, merged)


def patch_notes_scalars(
    path: Path,
    *,
    workspace: str,
    run_id: str,
    fields: dict[str, Any],
    expected_updated_ns: int | None = None,
) -> RunNotes:
    """PATCH-style atomic update: only fields explicitly present in
    `fields` are updated; others keep their current values. The
    read-merge-write happens under the same workspace lock so two
    concurrent partial PATCHes can't lose each other's changes.

    Accepts the same ``label`` / ``score`` keys that
    `NotesScalarsUpdate` declares. Unknown keys are ignored (caller
    should validate via Pydantic before calling).

    `expected_updated_ns` enforces optimistic concurrency the same
    way `write_notes_scalars` does — pass the client's `If-Match`
    ETag; mismatch raises `StaleNotes`.

    Pre-fix: the PUT route used `write_notes_scalars(label="",
    score=None)` for partial updates, silently clobbering the score
    a user had saved earlier in another tab. The skill's
    PUT-with-Pydantic-defaults smell, fired on the notes endpoint,
    journey 6.
    """
    with workspace_write_lock(workspace):
        current = read_notes(path, run_id=run_id)
        if expected_updated_ns is not None and expected_updated_ns != current.updated_ns:
            raise StaleNotes(
                current_updated_ns=current.updated_ns, expected=expected_updated_ns
            )
        # Only consume keys the schema knows about; everything else is
        # silently dropped per the route's documented contract.
        new_label = fields["label"] if "label" in fields else current.label
        new_score = fields["score"] if "score" in fields else current.score
        merged = RunNotes(
            run_id=run_id,
            label=new_label,
            score=new_score,
            comments=list(current.comments),
        )
        return _write_unlocked(path, merged)


class CommentLimitExceeded(Exception):
    """Raised by `append_comment` when `max_comments` would be crossed.
    Surfaces as HTTP 413 in the route layer; lets the limit be enforced
    BEFORE writing so two near-limit concurrent appends don't both land.
    """


def append_comment(
    path: Path,
    *,
    workspace: str,
    run_id: str,
    comment: Comment,
    max_comments: int | None = None,
) -> RunNotes:
    """Append a single comment atomically. Always succeeds (no ETag)
    unless `max_comments` is set and would be crossed — then raises
    `CommentLimitExceeded` BEFORE writing, holding the workspace lock
    so two concurrent near-limit appends serialize and the cap is
    truly enforced (not post-facto).

    Concurrent appends from two clients both land — that's the point of
    this endpoint vs. a full-document PUT.
    """
    with workspace_write_lock(workspace):
        current = read_notes(path, run_id=run_id)
        if max_comments is not None and len(current.comments) >= max_comments:
            raise CommentLimitExceeded(
                f"comment limit reached ({len(current.comments)}/{max_comments})"
            )
        merged = RunNotes(
            run_id=run_id,
            label=current.label,
            score=current.score,
            comments=[*current.comments, comment],
        )
        return _write_unlocked(path, merged)


def delete_comment(
    path: Path,
    *,
    workspace: str,
    run_id: str,
    ts_ns: int,
) -> RunNotes:
    """Remove a comment by `ts_ns`. No-op if no matching comment exists.

    `ts_ns` is unique enough at user-edit cadence; today's `Comment` has no
    explicit id field. If we ever support sub-millisecond batches from the
    same client, switch to a uuid.
    """
    with workspace_write_lock(workspace):
        current = read_notes(path, run_id=run_id)
        kept = [c for c in current.comments if c.ts_ns != ts_ns]
        merged = RunNotes(
            run_id=run_id,
            label=current.label,
            score=current.score,
            comments=kept,
        )
        return _write_unlocked(path, merged)


__all__ = [
    "Comment",
    "CommentLimitExceeded",
    "RunNotes",
    "StaleNotes",
    "append_comment",
    "delete_comment",
    "empty_notes",
    "notes_path",
    "read_notes",
    "write_notes",
    "write_notes_scalars",
]
