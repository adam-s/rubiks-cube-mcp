"""WebSocket pub/sub layer over JSONL run files.

A `Hub` owns one `SessionWatcher` task per (workspace, session_id) that has at
least one subscribed WebSocket. The watcher polls the session's `runs/` dir
every `POLL_INTERVAL` seconds, detects new `*.jsonl` files (= run started)
and growth in existing files (= events appended), reads only the byte-delta
since last poll, and broadcasts parsed events to all subscribers. When the
last subscriber disconnects, the watcher task is cancelled and forgotten.

The poll cadence is fine for our scale (single-user research process); we
explicitly chose poll-based over inotify/fsevents to keep the dep surface
to stdlib + aiofiles only.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

import observe
from fastapi import WebSocket

log = logging.getLogger("dashboard.realtime")

POLL_INTERVAL = 0.25  # seconds
HEARTBEAT_INTERVAL = 25.0  # seconds


def _read_delta(path, offset: int, end: int) -> bytes:
    with path.open("rb") as f:
        f.seek(offset)
        return f.read(end - offset)


class SessionWatcher:
    """Polls one session's runs/ dir and pushes new events to a Hub callback."""

    def __init__(
        self,
        workspace: str,
        session_id: str,
        on_event: asyncio.Queue[dict[str, Any]],
    ) -> None:
        self.workspace = workspace
        self.session_id = session_id
        self._queue = on_event
        # run_id -> byte offset already consumed
        self._offsets: dict[str, int] = {}
        # run_ids known to be ended (received a run_end event)
        self._ended: set[str] = set()
        self._task: asyncio.Task[None] | None = None

    def seed_offsets_to_current(self) -> None:
        """Pre-mark all existing run files as fully consumed so the watcher
        only emits events appended AFTER this point. Called once before
        start() so the snapshot path (read from disk) and the live path
        (this watcher) don't double-emit."""
        rdir = observe.runs_dir(self.workspace, self.session_id)
        if not rdir.exists():
            return
        for path in rdir.glob("*.jsonl"):
            try:
                self._offsets[path.stem] = path.stat().st_size
            except FileNotFoundError:
                continue

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._run(), name=f"watcher:{self.session_id}")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
            self._task = None

    async def _run(self) -> None:
        try:
            while True:
                await self._poll_once()
                await asyncio.sleep(POLL_INTERVAL)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            log.exception("SessionWatcher crashed for %s/%s", self.workspace, self.session_id)

    async def _poll_once(self) -> None:
        rdir = observe.runs_dir(self.workspace, self.session_id)
        if not rdir.exists():
            return
        for path in sorted(rdir.glob("*.jsonl")):
            run_id = path.stem
            try:
                size = path.stat().st_size
            except FileNotFoundError:
                continue
            prev = self._offsets.get(run_id)
            if prev is None:
                # New run file; announce it then read from 0.
                self._offsets[run_id] = 0
                await self._queue.put({"type": "run_start", "run_id": run_id})
                prev = 0
            if size <= prev:
                continue
            try:
                # Sync read inside the async loop is fine for our scale: tiny
                # delta reads at 4Hz on local disk. We listed aiofiles in deps
                # for callers who want to swap this in, but stdlib is simpler.
                chunk = await asyncio.to_thread(_read_delta, path, prev, size)
            except FileNotFoundError:
                continue
            # Only consume up to the last newline; partial trailing line is left.
            last_nl = chunk.rfind(b"\n")
            if last_nl == -1:
                continue
            consumed = chunk[: last_nl + 1]
            self._offsets[run_id] = prev + len(consumed)
            for raw in consumed.splitlines():
                line = raw.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    log.warning("skipping malformed JSONL line in %s", path)
                    continue
                await self._queue.put({"type": "event", "run_id": run_id, "event": obj})
                if obj.get("kind") == "run_end" and run_id not in self._ended:
                    self._ended.add(run_id)
                    await self._queue.put(
                        {
                            "type": "run_end",
                            "run_id": run_id,
                            "status": obj.get("status", "ended"),
                        }
                    )


class _Subscription:
    """One watcher + queue + fan-out task + heartbeat, shared by N WS clients."""

    def __init__(self, workspace: str, session_id: str) -> None:
        self.workspace = workspace
        self.session_id = session_id
        self.clients: set[WebSocket] = set()
        self._queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self.watcher = SessionWatcher(workspace, session_id, self._queue)
        self._fanout_task: asyncio.Task[None] | None = None
        self._heartbeat_task: asyncio.Task[None] | None = None

    def start(self) -> None:
        self.watcher.seed_offsets_to_current()
        self.watcher.start()
        self._fanout_task = asyncio.create_task(self._fanout(), name=f"fanout:{self.session_id}")
        self._heartbeat_task = asyncio.create_task(
            self._heartbeat(), name=f"heartbeat:{self.session_id}"
        )

    async def stop(self) -> None:
        await self.watcher.stop()
        for t in (self._fanout_task, self._heartbeat_task):
            if t is not None:
                t.cancel()
                try:
                    await t
                except (asyncio.CancelledError, Exception):  # noqa: BLE001
                    pass
        self._fanout_task = None
        self._heartbeat_task = None

    async def _fanout(self) -> None:
        try:
            while True:
                msg = await self._queue.get()
                await self._broadcast(msg)
        except asyncio.CancelledError:
            raise

    async def _heartbeat(self) -> None:
        try:
            while True:
                await asyncio.sleep(HEARTBEAT_INTERVAL)
                await self._broadcast({"type": "ping"})
        except asyncio.CancelledError:
            raise

    async def _broadcast(self, msg: dict[str, Any]) -> None:
        dead: list[WebSocket] = []
        for ws in list(self.clients):
            try:
                await ws.send_json(msg)
            except Exception:  # noqa: BLE001
                dead.append(ws)
        for ws in dead:
            self.clients.discard(ws)


class Hub:
    """In-memory pub/sub keyed on (workspace, session_id)."""

    def __init__(self) -> None:
        self._subs: dict[tuple[str, str], _Subscription] = {}
        self._workspace_subs: dict[str, set[WebSocket]] = {}
        self._lock = asyncio.Lock()

    async def subscribe_workspace(self, workspace: str, ws: WebSocket) -> None:
        """Project-level fan-out for lifecycle messages (`run_started`,
        `run_cancelled`, `run_ended`). Independent of session subscriptions."""
        async with self._lock:
            self._workspace_subs.setdefault(workspace, set()).add(ws)
        observe.log("dashboard.ws.subscribe_workspace", "ok", {"workspace": workspace})

    async def unsubscribe_workspace(self, workspace: str, ws: WebSocket) -> None:
        async with self._lock:
            subs = self._workspace_subs.get(workspace)
            if subs is None:
                return
            subs.discard(ws)
            if not subs:
                del self._workspace_subs[workspace]
        observe.log("dashboard.ws.unsubscribe_workspace", "ok", {"workspace": workspace})

    async def publish_workspace(self, workspace: str, msg: dict[str, Any]) -> None:
        clients = list(self._workspace_subs.get(workspace, ()))
        dead: list[WebSocket] = []
        for ws in clients:
            try:
                await ws.send_json(msg)
            except Exception:  # noqa: BLE001
                dead.append(ws)
        if dead:
            # Discard only the exact WebSocket instances that failed; a new
            # subscriber registered during the await window must be preserved.
            async with self._lock:
                subs = self._workspace_subs.get(workspace)
                if subs:
                    for ws in dead:
                        subs.discard(ws)

    async def subscribe(self, workspace: str, session_id: str, ws: WebSocket) -> None:
        async with self._lock:
            key = (workspace, session_id)
            sub = self._subs.get(key)
            if sub is None:
                sub = _Subscription(workspace, session_id)
                self._subs[key] = sub
                sub.start()
            sub.clients.add(ws)
        observe.log(
            "dashboard.ws.subscribe",
            "ok",
            {"workspace": workspace, "session": session_id},
        )

        # Send initial snapshot from disk. We do this AFTER registering so any
        # events appended between snapshot read and live stream get delivered
        # by the watcher (which started from offset 0 of any pre-existing
        # files and will dedupe via offsets — though clients may briefly see
        # a snapshot event echoed live; acceptable for v1).
        await ws.send_json({"type": "snapshot_start"})
        try:
            runs = observe.list_runs(workspace, session_id)
        except Exception:  # noqa: BLE001
            runs = []
        # Oldest-first feels more natural for replay.
        runs_sorted = sorted(runs, key=lambda r: r.get("started_ns") or 0)
        for r in runs_sorted:
            run_id = r["run_id"]
            try:
                events = observe.read_events(workspace, session_id, run_id)
            except FileNotFoundError:
                continue
            for ev in events:
                await ws.send_json({"type": "event", "run_id": run_id, "event": ev})
        await ws.send_json({"type": "snapshot_end"})

    async def unsubscribe(self, workspace: str, session_id: str, ws: WebSocket) -> None:
        async with self._lock:
            key = (workspace, session_id)
            sub = self._subs.get(key)
            if sub is None:
                return
            sub.clients.discard(ws)
            if not sub.clients:
                del self._subs[key]
                # Stop outside the lock would be nicer, but stop() is fast
                # (cancellation only); doing it here avoids races on key.
                await sub.stop()

    async def shutdown(self) -> None:
        async with self._lock:
            subs = list(self._subs.values())
            self._subs.clear()
        for sub in subs:
            await sub.stop()
