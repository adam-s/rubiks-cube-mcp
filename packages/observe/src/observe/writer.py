"""Run lifecycle + JSONL append.

A `Run` is the unit of observation. Callers obtain one from `start_run()`
(or `Run.from_env()` for cross-process side-channel writers) and then
`run.log(kind, **data)` for each event, ending with `run.end(status)`.

There is no module-level state. Multiple Runs can coexist in one process,
and the same Run can be reconstructed in a child process via env vars.
"""

from __future__ import annotations

import json
import os
import secrets
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from observe.env import fingerprint
from observe.paths import run_path, session_dir

# Hard cap on a single `thinking` field. Sized so the full JSONL envelope
# (timestamp + kind + other fields + thinking) stays under PIPE_BUF (4096
# bytes on Linux) — only writes <= PIPE_BUF are guaranteed atomic for
# O_APPEND fds with concurrent writers (e.g. the mcp_server side-channel).
# 3 KiB leaves ~1 KiB of headroom for the JSON envelope.
_MAX_THINKING_BYTES = 3 * 1024


def _new_id() -> str:
    # 8 hex chars = 32 bits of entropy per second; collision-free in practice
    # for the parallel-run scale this project handles.
    return f"{int(time.time())}-{secrets.token_hex(8)}"


def start_session(workspace: str = "default", meta: dict[str, Any] | None = None) -> str:
    sid = _new_id()
    sdir = session_dir(workspace, sid)
    (sdir / "session.meta.json").write_text(
        json.dumps(
            {"started_ns": time.time_ns(), "meta": meta or {}},
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )
    return sid


@dataclass(frozen=True)
class Run:
    workspace: str
    session_id: str
    run_id: str

    @property
    def path(self) -> Path:
        return run_path(self.workspace, self.session_id, self.run_id)

    def log(self, kind: str, **data: Any) -> None:
        thinking = data.get("thinking")
        if isinstance(thinking, str) and len(thinking) > _MAX_THINKING_BYTES:
            extra = len(thinking) - _MAX_THINKING_BYTES
            data["thinking"] = (
                thinking[:_MAX_THINKING_BYTES] + f"…<truncated {extra} bytes>"
            )
        line = json.dumps(
            {"ts_ns": time.time_ns(), "kind": kind, **data}, separators=(",", ":")
        )
        payload = line.encode("utf-8") + b"\n"
        # Single os.write of an O_APPEND fd: atomic up to PIPE_BUF, and the
        # OS guarantees writes land at end-of-file even with concurrent writers.
        fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
        try:
            os.write(fd, payload)
        finally:
            os.close(fd)

    def end(self, status: str = "abandoned", **extra: Any) -> None:
        self.log("run_end", status=status, **extra)

    def env(self) -> dict[str, str]:
        """Env vars sufficient to rehydrate this Run in a child process."""
        return {
            "RUBIKS_WORKSPACE": self.workspace,
            "RUBIKS_SESSION_ID": self.session_id,
            "RUBIKS_RUN_ID": self.run_id,
        }

    @classmethod
    def from_env(cls) -> Run | None:
        ws = os.environ.get("RUBIKS_WORKSPACE")
        sid = os.environ.get("RUBIKS_SESSION_ID")
        rid = os.environ.get("RUBIKS_RUN_ID")
        if not (ws and sid and rid):
            return None
        return cls(workspace=ws, session_id=sid, run_id=rid)


def start_run(
    workspace: str = "default",
    session_id: str | None = None,
    meta: dict[str, Any] | None = None,
    scramble: str | None = None,
    run_id: str | None = None,
) -> Run:
    """Mint a run. If session_id is None, a fresh session is created.

    If run_id is provided, it is used verbatim (lets callers reserve an id
    up-front and pass it down to the run path). Otherwise a fresh id is minted.
    """
    if session_id is None:
        session_id = start_session(workspace=workspace)
    if run_id is not None:
        if run_path(workspace, session_id, run_id).exists():
            raise FileExistsError(
                f"run_id collision: {workspace}/{session_id}/{run_id}.jsonl already exists"
            )
        rid = run_id
    else:
        rid = _new_id()
    run = Run(workspace=workspace, session_id=session_id, run_id=rid)
    merged_meta: dict[str, Any] = dict(meta or {})
    # Inject the env fingerprint into run_start.meta.env (do not clobber if
    # caller already supplied one — they may be replaying a prior run).
    merged_meta.setdefault("env", dict(fingerprint()))
    merged_meta.setdefault("workspace_id", workspace)
    run.log(
        "run_start",
        run_id=rid,
        workspace=workspace,
        session_id=session_id,
        scramble=scramble,
        meta=merged_meta,
    )
    return run
