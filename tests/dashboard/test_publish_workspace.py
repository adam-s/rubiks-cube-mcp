"""publish_workspace removes only the failing client (by identity)."""

from __future__ import annotations

import pytest
from dashboard.realtime import Hub

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class _FakeWS:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.received: list[dict] = []

    async def send_json(self, msg: dict) -> None:
        if self.fail:
            raise RuntimeError("boom")
        self.received.append(msg)


async def test_publish_only_drops_failing_ws():
    hub = Hub()
    good = _FakeWS()
    bad = _FakeWS(fail=True)
    await hub.subscribe_workspace("w", good)  # type: ignore[arg-type]
    await hub.subscribe_workspace("w", bad)  # type: ignore[arg-type]

    await hub.publish_workspace("w", {"type": "x"})

    subs = hub._workspace_subs["w"]
    assert good in subs
    assert bad not in subs

    await hub.publish_workspace("w", {"type": "y"})
    assert {"type": "y"} in good.received
