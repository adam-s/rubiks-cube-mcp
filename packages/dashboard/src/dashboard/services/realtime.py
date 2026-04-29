"""Realtime service.

Thin facade over `dashboard.realtime.Hub`. Today it just forwards typed
domain events to the per-workspace WS channel. Phase 5 (resumable WS)
will grow this with epoch + seq stamping; landing the seam now keeps
that future change scoped to one file.
"""

from __future__ import annotations

from typing import Any

from dashboard.realtime import Hub


class RealtimeService:
    def __init__(self, hub: Hub) -> None:
        self.hub = hub

    async def publish_workspace(self, workspace: str, msg: dict[str, Any]) -> None:
        # Phase 5 will stamp `epoch`/`seq`/`ts_ns` here before delegating.
        await self.hub.publish_workspace(workspace, msg)

    async def publish_ui(self, msg: dict[str, Any]) -> int:
        """Fan out a player-piano UI command and return the live
        subscriber count that received it. 0 ⇒ no dashboard tab open
        (or every tab disconnected before the send completed)."""
        return await self.hub.publish_ui(msg)

    def count_ui_subscribers(self) -> int:
        return self.hub.count_ui_subscribers()

    def last_published_ui(self) -> dict[str, Any] | None:
        return self.hub.last_published_ui


__all__ = ["RealtimeService"]
