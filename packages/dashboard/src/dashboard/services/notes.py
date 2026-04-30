"""Notes service.

Wraps the observe.notes helpers (`write_notes_scalars`, `append_comment`,
`delete_comment`, `read_notes`). Routes parse Pydantic models and pass
straight through; this module owns lock acquisition, ETag handling, and
sidecar path resolution.
"""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

import observe
from observe.notes import (
    Comment,
    CommentLimitExceeded,
    RunNotes,
    StaleNotes,
    append_comment,
    delete_comment,
    notes_path,
    read_notes,
    write_notes_scalars,
)


class NotesService:
    """All operations are workspace-scoped and run-id-scoped. The caller
    is responsible for `_validate_slug` / 404 checks at the route layer.
    """

    def get(self, workspace: str, session_id: str, run_id: str) -> RunNotes:
        jsonl = observe.run_path(workspace, session_id, run_id)
        return read_notes(notes_path(jsonl), run_id=run_id)

    def update_scalars(
        self,
        workspace: str,
        session_id: str,
        run_id: str,
        *,
        label: str,
        score: float | None,
        expected_updated_ns: int | None = None,
    ) -> RunNotes:
        """Atomic scalar PUT under the workspace write lock. Raises
        `StaleNotes` on ETag mismatch — caller surfaces 412.
        """
        jsonl = observe.run_path(workspace, session_id, run_id)
        return write_notes_scalars(
            notes_path(jsonl),
            workspace=workspace,
            run_id=run_id,
            label=label,
            score=score,
            expected_updated_ns=expected_updated_ns,
        )

    def append_comment(
        self,
        workspace: str,
        session_id: str,
        run_id: str,
        *,
        ts_ns: int,
        author: str,
        body: str,
        max_comments: int | None = None,
    ) -> RunNotes:
        """Append a comment. When `max_comments` is set, the cap is
        enforced INSIDE the workspace lock (raising `CommentLimitExceeded`)
        so two near-limit concurrent appends serialize and only one
        wins — fixing the post-write race the route layer used to
        check after the fact."""
        jsonl = observe.run_path(workspace, session_id, run_id)
        return append_comment(
            notes_path(jsonl),
            workspace=workspace,
            run_id=run_id,
            comment=Comment(ts_ns=ts_ns, author=author, body=body),
            max_comments=max_comments,
        )

    def delete_comment(
        self, workspace: str, session_id: str, run_id: str, *, ts_ns: int
    ) -> RunNotes:
        jsonl = observe.run_path(workspace, session_id, run_id)
        return delete_comment(notes_path(jsonl), workspace=workspace, run_id=run_id, ts_ns=ts_ns)

    @staticmethod
    def jsonl_path(workspace: str, session_id: str, run_id: str) -> Path:
        return observe.run_path(workspace, session_id, run_id)

    @staticmethod
    def to_dict(notes: RunNotes) -> dict:
        return asdict(notes)


__all__ = ["CommentLimitExceeded", "NotesService", "StaleNotes"]
