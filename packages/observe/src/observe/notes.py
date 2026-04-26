"""Run notes sidecar.

Lives next to the run JSONL as `<run_id>.notes.json`. Mutable; written by
the user via the dashboard, or by future critic agents. Absent file = no
notes (UI treats both equivalently).
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Comment:
    ts_ns: int
    author: str
    body: str


@dataclass(frozen=True)
class RunNotes:
    run_id: str
    label: str = ""
    tags: list[str] = field(default_factory=list)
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
        tags=list(doc.get("tags", [])),
        score=doc.get("score"),
        comments=comments,
        updated_ns=int(doc.get("updated_ns", 0)),
    )


def write_notes(path: Path, notes: RunNotes) -> RunNotes:
    updated = RunNotes(
        run_id=notes.run_id,
        label=notes.label,
        tags=list(notes.tags),
        score=notes.score,
        comments=list(notes.comments),
        updated_ns=time.time_ns(),
    )
    payload: dict[str, Any] = asdict(updated)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, path)
    return updated


__all__ = ["Comment", "RunNotes", "notes_path", "empty_notes", "read_notes", "write_notes"]
