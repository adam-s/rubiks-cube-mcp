"""Typed request bodies for HTTP routes.

Each model captures the wire shape FastAPI parses from the request body.
Validation that today lives as hand-rolled `if not isinstance(...)` chains
in `api.py` moves here as field constraints. The route handlers go from
~20 lines of validation each to ~5 lines of "parse → service → response."

The models intentionally stay close to today's wire shape so the
frontend doesn't need to migrate in Phase 2 — only the backend changes.
"""

from __future__ import annotations

from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


# Limits — moved here from `api.py` so they're discoverable next to the
# fields they apply to. Anything not yet expressible as a Pydantic
# constraint (e.g. body-size cap) stays at the route layer.
_LABEL_MAX = 200
_TAG_MAX = 64
_TAGS_MAX = 64
_COMMENT_BODY_MAX = 8 * 1024


class _Strict(BaseModel):
    """Common config: forbid extra fields by default? No — today's clients
    sometimes send forward-compat fields and we don't want 422s on those.
    Use the default (allow + ignore on serialize)."""

    model_config = ConfigDict(extra="ignore")


# ---- Workspaces -------------------------------------------------------------


class WorkspaceCreate(_Strict):
    id: str = Field(min_length=1)
    name: str | None = None
    description: str = ""
    default_provider: str | None = None
    default_model: str | None = None
    default_tool_set: str | None = None
    tags: list[str] = Field(default_factory=list)


class WorkspaceUpdate(_Strict):
    """PUT body for `/api/workspaces/{ws}`. All fields optional — server
    merges onto the stored doc inside the workspace lock.
    """

    name: str | None = None
    description: str | None = None
    default_provider: str | None = None
    default_model: str | None = None
    default_tool_set: str | None = None
    tags: list[str] | None = None


# ---- Prompts ----------------------------------------------------------------


class PromptSave(_Strict):
    """POST body for `/api/workspaces/{ws}/prompts`.

    `id` absent → mint a new prompt at version 1.
    `id` present → append a new version with this body (idempotent if
    body+name match the current head).
    `name` is required when minting; for an existing prompt the server
    inherits from the stored doc.
    """

    id: str | None = None
    name: str | None = None
    body: str
    variables: list[str] | None = None
    tags: list[str] | None = None


# ---- Agents -----------------------------------------------------------------


class AgentCreate(_Strict):
    name: str = Field(min_length=1)
    provider: str = Field(min_length=1)
    model: str | None = None
    tool_set: str | None = None
    prompt_id: str | None = None
    default_config: dict[str, Any] = Field(default_factory=dict)
    kind: str = "solver"


class AgentPatch(_Strict):
    """PATCH body for `/api/workspaces/{ws}/agents/{id}`.

    Field-merge inside the lock. `provider` is rejected as immutable.
    Only present fields are touched.
    """

    name: str | None = None
    model: str | None = None
    tool_set: str | None = None
    prompt_id: str | None = None
    default_config: dict[str, Any] | None = None
    kind: str | None = None


# ---- Runs / launch ----------------------------------------------------------


class LaunchRequest(_Strict):
    """POST body for `/api/workspaces/{ws}/runs`.

    The route fills `workspace` from the URL before constructing the
    LaunchSpec, so it's optional here. Everything else mirrors the
    LaunchSpec shape.
    """

    workspace: str | None = None
    agent_id: str | None = None
    provider: str | None = None
    model: str | None = None
    prompt_id: str | None = None
    prompt_version_id: str | None = None
    prompt_text: str | None = None
    tools: list[str] | None = None
    config_override: dict[str, Any] = Field(default_factory=dict)
    axes: dict[str, list[Any]] | None = None
    parent_run_id: str | None = None
    max_turns: int | None = None
    wall_seconds: float | None = None
    fake_scenario: str | None = None
    fake_seed: int | None = None


# ---- Notes ------------------------------------------------------------------


_BoundedTag = Annotated[str, StringConstraints(max_length=_TAG_MAX)]


class NotesScalarsUpdate(_Strict):
    """PUT body for `/api/.../notes`. Comments-in-body are silently
    ignored (clients append/delete comments via the dedicated endpoints).
    """

    label: str = Field(default="", max_length=_LABEL_MAX)
    tags: list[_BoundedTag] = Field(default_factory=list, max_length=_TAGS_MAX)
    score: float | None = None

    # Allow `comments` in the body for backwards compat — see
    # api.py:api_put_run_notes_scoped — but the field is dropped on parse
    # because it's not declared here and `extra="ignore"`.


class NotesCommentAppend(_Strict):
    """POST body for `/api/.../notes/comments`."""

    ts_ns: int
    author: str
    body: str = Field(max_length=_COMMENT_BODY_MAX)


__all__ = [
    "AgentCreate",
    "AgentPatch",
    "LaunchRequest",
    "NotesCommentAppend",
    "NotesScalarsUpdate",
    "PromptSave",
    "WorkspaceCreate",
    "WorkspaceUpdate",
]
