"""Service layer extracted from `dashboard.api`.

Each service is a thin wrapper around the corresponding `observe.*` store
+ realtime broadcast. Routes call these methods instead of inlining the
business logic; tests can construct services directly without spinning
up FastAPI.

Module-level instances (`notes_service`, etc.) match today's
`_prompt_store` / `_agent_store` pattern and let route handlers stay
import-only. A full DI / `app.state` migration is intentionally out of
scope — it's aesthetic, not load-bearing.
"""

from __future__ import annotations

from dashboard.realtime import Hub
from dashboard.services.agents import AgentService
from dashboard.services.notes import NotesService
from dashboard.services.orchestrator import (
    LoopAlreadyExists,
    LoopNotFound,
    OrchestratorCallable,
    OrchestratorPlan,
    OrchestratorService,
)
from dashboard.services.prompts import PromptService
from dashboard.services.realtime import RealtimeService
from dashboard.services.runs import RunService
from dashboard.services.workspaces import WorkspaceService

__all__ = [
    "AgentService",
    "Hub",
    "LoopAlreadyExists",
    "LoopNotFound",
    "NotesService",
    "OrchestratorCallable",
    "OrchestratorPlan",
    "OrchestratorService",
    "PromptService",
    "RealtimeService",
    "RunService",
    "WorkspaceService",
]
