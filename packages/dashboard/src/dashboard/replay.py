"""Replay a captured JSONL tape into a fresh data dir at original cadence.

Usage:
    python -m dashboard.replay <tape.jsonl>

Boots the dashboard on http://127.0.0.1:8765, then writes the tape's events
to a new run file at their original inter-event delays. The existing
SessionWatcher picks them up and broadcasts over WebSocket exactly as it
would for a live run. No changes to the Hub or frontend.

Tape lines are renamed: project=`replay`, session=tape stem, run_id=tape stem.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

import observe
import uvicorn


async def _stream(
    tape: Path,
    project: str,
    session_id: str,
    run_id: str,
    speed: float = 1.0,
    min_delay: float = 0.0,
) -> None:
    lines = [ln for ln in tape.read_text().splitlines() if ln.strip()]
    if not lines:
        return
    events = [json.loads(ln) for ln in lines]

    runs = observe.runs_dir(project, session_id)
    runs.mkdir(parents=True, exist_ok=True)
    out = runs / f"{run_id}.jsonl"
    out.write_text("")  # truncate

    base_ts = events[0].get("ts_ns") or 0
    prev_ts = base_ts

    with out.open("a") as f:
        for ev in events:
            ts = ev.get("ts_ns") or prev_ts
            orig = max(0.0, (ts - prev_ts) / 1e9)
            delay = max(min_delay, orig / max(speed, 1e-6))
            prev_ts = ts
            await asyncio.sleep(delay)
            ev = {**ev, "run_id": run_id, "session_id": session_id, "project": project}
            f.write(json.dumps(ev) + "\n")
            f.flush()


async def _serve(port: int) -> None:
    config = uvicorn.Config(
        "dashboard.app:app", host="127.0.0.1", port=port, log_level="warning"
    )
    server = uvicorn.Server(config)
    await server.serve()


async def _main(tape: Path, port: int, speed: float, min_delay: float) -> None:
    project = "replay"
    name = tape.stem
    session_id = name
    run_id = name

    server_task = asyncio.create_task(_serve(port))
    # Give uvicorn a moment to bind so the snapshot read on first WS subscribe
    # sees an empty runs dir (then events stream in live).
    await asyncio.sleep(1.0)
    print(
        f"[replay] open http://127.0.0.1:{port}/?project={project}&session={session_id}"
        f"  (speed={speed}x, min-delay={min_delay}s)",
        flush=True,
    )
    stream_task = asyncio.create_task(
        _stream(tape, project, session_id, run_id, speed=speed, min_delay=min_delay)
    )
    try:
        await stream_task
        print("[replay] tape exhausted; server still up — Ctrl-C to exit", flush=True)
        await server_task
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
    finally:
        server_task.cancel()


def main() -> int:
    p = argparse.ArgumentParser(prog="dashboard.replay")
    p.add_argument("tape", type=Path)
    p.add_argument("--port", type=int, default=8765)
    p.add_argument(
        "--speed",
        type=float,
        default=1.0,
        help="playback speed multiplier; <1 slows, >1 speeds up. Preserves relative timing.",
    )
    p.add_argument(
        "--min-delay",
        type=float,
        default=0.0,
        help="minimum seconds between events; floors very fast bursts.",
    )
    args = p.parse_args()

    if not args.tape.exists():
        print(f"tape not found: {args.tape}", file=sys.stderr)
        return 2
    if not os.environ.get("RUBIKS_DATA_DIR"):
        print("RUBIKS_DATA_DIR must be set (use a fresh tmp dir)", file=sys.stderr)
        return 2

    try:
        asyncio.run(_main(args.tape, args.port, speed=args.speed, min_delay=args.min_delay))
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
