"""Pydantic request models for the dashboard API.

Phase 2 lands request shapes only. Response models stay as today's
`asdict(...)` dicts until Phase 4c when service return types stabilize.
"""

from dashboard.schemas.requests import (
    AgentCreate,
    AgentPatch,
    LaunchRequest,
    LoopStartRequest,
    NotesCommentAppend,
    NotesScalarsUpdate,
    PromptSave,
    UICommand,
    WorkspaceCreate,
    WorkspaceUpdate,
)

__all__ = [
    "AgentCreate",
    "AgentPatch",
    "LaunchRequest",
    "LoopStartRequest",
    "NotesCommentAppend",
    "NotesScalarsUpdate",
    "PromptSave",
    "UICommand",
    "WorkspaceCreate",
    "WorkspaceUpdate",
]
