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


__all__ = ["RealtimeService"]
