"""Structured debug logging — Python sibling of `web/src/lib/debug.ts`.

Both sides emit the same JSONL line shape to one file at
`$RUBIKS_DATA_DIR/debug.jsonl`, so a single tail merges browser and
server activity into one timeline:

    {"ts_ns": 1730000000123456789, "src": "py", "loc": "dashboard.api",
     "msg": "POST /workspaces", "data": {...}}

The TS adapter (`debug.ts`) batches identical lines through
`POST /api/_debug/log` to the same file. Both sources are time-ordered
by `ts_ns`.

`DEBUG` is on by default; set `RUBIKS_DEBUG=0` to silence. When silent,
`log()` and `log_err()` short-circuit before evaluating any callable
`data` — zero cost in hot loops.
"""

from __future__ import annotations

import json
import os
import sys
import time
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Any

from observe.paths import data_dir

# Public API ----------------------------------------------------------------

DEBUG: bool = os.environ.get("RUBIKS_DEBUG", "1").lower() not in ("0", "", "false", "no")

DataLike = dict[str, Any] | Callable[[], dict[str, Any]] | None


def log(loc: str, msg: str, data: DataLike = None) -> None:
    """Append one structured line to debug.jsonl. No-op when DEBUG is off.

    `data` may be a dict or a zero-arg callable that returns one. The
    callable is only invoked when DEBUG is on, so expensive snapshots
    cost nothing in production.
    """
    if not DEBUG:
        return
    payload: dict[str, Any] = {
        "ts_ns": time.time_ns(),
        "src": "py",
        "loc": loc,
        "msg": msg,
    }
    if data is not None:
        payload["data"] = _materialize(data)
    _write_line(payload)


def log_err(loc: str, msg: str, err: BaseException | str) -> None:
    """Same shape as `log()` plus `level: "error"` and an exception summary."""
    if not DEBUG:
        return
    if isinstance(err, BaseException):
        err_payload = {
            "type": type(err).__name__,
            "args": [repr(a) for a in err.args],
            "traceback": traceback.format_exception(type(err), err, err.__traceback__),
        }
    else:
        err_payload = {"type": "str", "args": [str(err)], "traceback": []}
    payload: dict[str, Any] = {
        "ts_ns": time.time_ns(),
        "src": "py",
        "level": "error",
        "loc": loc,
        "msg": msg,
        "data": {"err": err_payload},
    }
    _write_line(payload)


# Internals -----------------------------------------------------------------

# Per-line ceiling stays under PIPE_BUF (4 KiB on Linux/macOS) so concurrent
# O_APPEND writes from sibling processes don't tear lines.
_MAX_LINE_BYTES = 3 * 1024
_ROTATE_AT_BYTES = 10 * 1024 * 1024


def debug_path() -> Path:
    return data_dir() / "debug.jsonl"


def _materialize(data: DataLike) -> Any:
    if data is None:
        return None
    if callable(data):
        try:
            return data()
        except Exception as e:  # noqa: BLE001 — never let logging raise
            return {"_error": f"{type(e).__name__}: {e}"}
    return data


def _serialize(payload: dict[str, Any]) -> bytes:
    """Encode one line, truncating `data` if the whole would exceed PIPE_BUF."""
    try:
        line = (json.dumps(payload, separators=(",", ":"), default=str) + "\n").encode("utf-8")
    except (TypeError, ValueError) as e:
        # Last-ditch: drop unserializable data, keep the framing line.
        fallback = dict(payload)
        fallback["data"] = {"_unserializable": f"{type(e).__name__}: {e}"}
        line = (json.dumps(fallback, separators=(",", ":")) + "\n").encode("utf-8")
    if len(line) > _MAX_LINE_BYTES:
        # Drop or truncate `data`, keep the framing line so the timeline
        # still records that the event happened.
        truncated = dict(payload)
        truncated["data"] = {"_truncated": f"line was {len(line)}B, cap is {_MAX_LINE_BYTES}B"}
        line = (json.dumps(truncated, separators=(",", ":")) + "\n").encode("utf-8")
    return line


def _maybe_rotate(path: Path) -> None:
    try:
        if path.exists() and path.stat().st_size > _ROTATE_AT_BYTES:
            backup = path.with_suffix(path.suffix + f".{int(time.time())}.bak")
            os.replace(path, backup)
    except OSError:
        # Rotation is best-effort; never block a log write.
        pass


def _write_line(payload: dict[str, Any]) -> None:
    line = _serialize(payload)
    path = debug_path()
    _maybe_rotate(path)
    try:
        # O_APPEND so concurrent writers don't clobber each other; single
        # write() call so the line lands atomically (under PIPE_BUF).
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
        try:
            os.write(fd, line)
        finally:
            os.close(fd)
    except OSError as e:
        # Telemetry must never crash the caller. Last-resort surface to stderr.
        sys.stderr.write(f"observe.debug: failed to write {path}: {e}\n")


__all__ = ["DEBUG", "log", "log_err", "debug_path"]
