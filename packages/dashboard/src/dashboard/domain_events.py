"""Typed domain events: the single vocabulary used by realtime broadcast,
materialized indexes, and the frontend invalidator.

Phase 0 lands these as plain dataclasses. Phase 2 (Pydantic) replaces with
BaseModel; Phase 5 (resumable WS) gives `epoch` + `seq` real values from
the live RealtimeService.

The wire format `to_realtime_message` produces matches today's
`RealtimeMessage` shape in `web/src/lib/api.ts` so socket consumers don't
need to change until Phase 5.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class _Base:
    """Common envelope for every domain event.

    `epoch` / `seq` are populated by the realtime service at publish time.
    Phase 0 leaves them empty so the event types are usable before Phase 5
    lands the protocol.
    """

    epoch: str
    seq: int
    ts_ns: int
    workspace: str


@dataclass(frozen=True)
class RunStarted(_Base):
    run_id: str
    session_id: str
    kind: str
    meta: dict[str, Any] = field(default_factory=dict)
    parent_run_id: str | None = None
    sweep_id: str | None = None


@dataclass(frozen=True)
class RunEnded(_Base):
    run_id: str
    session_id: str
    status: str  # "completed" | "failed" | "cancelled"


@dataclass(frozen=True)
class RunCancelled(_Base):
    run_id: str
    session_id: str


@dataclass(frozen=True)
class PromptChanged(_Base):
    prompt_id: str
    head_version_id: str | None = None


@dataclass(frozen=True)
class PromptDeleted(_Base):
    prompt_id: str


@dataclass(frozen=True)
class AgentChanged(_Base):
    agent_id: str


@dataclass(frozen=True)
class AgentDeleted(_Base):
    agent_id: str


DomainEvent = (
    RunStarted
    | RunEnded
    | RunCancelled
    | PromptChanged
    | PromptDeleted
    | AgentChanged
    | AgentDeleted
)


# Map event types to their realtime "type" strings. Today's wire vocabulary
# is preserved exactly so existing socket.svelte.ts handlers keep working
# until Phase 5 expands the protocol.
_REALTIME_TYPE: dict[type, str] = {
    RunStarted: "run_started",
    RunEnded: "run_ended",
    RunCancelled: "run_cancelled",
    PromptChanged: "prompt_changed",
    PromptDeleted: "prompt_deleted",
    AgentChanged: "agent_changed",
    AgentDeleted: "agent_deleted",
}


def to_realtime_message(event: DomainEvent) -> dict[str, Any]:
    """Serialize a domain event to the wire shape WS subscribers receive.

    Output: `{type, epoch, seq, ts_ns, workspace, ...kind-specific fields}`.
    """
    return {"type": _REALTIME_TYPE[type(event)], **asdict(event)}


def to_index_entry(event: RunEnded) -> dict[str, Any]:
    """Project a RunEnded event into a `runs.index.json` entry shape.

    Phase 3 expands this with summary fields (cost, solved, tokens, etc.)
    by reading the run's summary sidecar at index-write time. Phase 0
    just defines the projection point so Phase 3 has a stable input.
    """
    return {
        "run_id": event.run_id,
        "workspace": event.workspace,
        "session_id": event.session_id,
        "status": event.status,
        "ended_ns": event.ts_ns,
    }


__all__ = [
    "AgentChanged",
    "AgentDeleted",
    "DomainEvent",
    "PromptChanged",
    "PromptDeleted",
    "RunCancelled",
    "RunEnded",
    "RunStarted",
    "to_index_entry",
    "to_realtime_message",
]
