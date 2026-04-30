"""Typed request bodies for HTTP routes.

Each model captures the wire shape FastAPI parses from the request body.
Validation that today lives as hand-rolled `if not isinstance(...)` chains
in `api.py` moves here as field constraints. The route handlers go from
~20 lines of validation each to ~5 lines of "parse → service → response."

The models intentionally stay close to today's wire shape so the
frontend doesn't need to migrate in Phase 2 — only the backend changes.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

# Limits — moved here from `api.py` so they're discoverable next to the
# fields they apply to. Anything not yet expressible as a Pydantic
# constraint (e.g. body-size cap) stays at the route layer.
_LABEL_MAX = 200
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


class WorkspaceUpdate(_Strict):
    """PUT body for `/api/workspaces/{ws}`. All fields optional — server
    merges onto the stored doc inside the workspace lock.
    """

    name: str | None = None
    description: str | None = None
    default_provider: str | None = None
    default_model: str | None = None
    default_tool_set: str | None = None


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


class CoachPromptCreate(_Strict):
    """POST body for `/api/workspaces/{ws}/coach-prompts`.

    `body` defaults server-side to `CoachPromptView.default_body()` so
    a "+ new coach prompt" button can fire with just a name. Pass an
    explicit body to override the seed.
    """

    name: str
    body: str | None = None


class TargetPromptCreate(_Strict):
    """POST body for `/api/workspaces/{ws}/target-prompts`.

    `body` defaults to empty since target prompts are domain-specific
    and have no useful starter template. Pass an explicit body to
    populate v1 directly (e.g. when scripting a workspace).
    """

    name: str
    body: str | None = None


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


# ---- Evolution loops --------------------------------------------------------


class LoopStartRequest(_Strict):
    """POST body for `/api/workspaces/{ws}/loops`.

    `cost_budget_usd` is required (no default) — the dashboard refuses
    to start a loop that has no spend ceiling. `iteration_budget` is
    also required so an LLM-induced infinite loop has a hard upper
    bound on top of the cost ceiling.

    `score_target` is optional. When set, the loop terminates early on
    the first iteration whose score crosses the threshold; absent, the
    loop runs to its iteration / cost budget.
    """

    target_prompt_id: str = Field(min_length=1)
    orchestrator_agent_id: str = Field(min_length=1)
    solver_agent_id: str = Field(min_length=1)
    iteration_budget: int = Field(gt=0, le=100)
    cost_budget_usd: float = Field(gt=0.0, le=100.0)
    score_target: float | None = Field(default=None, ge=0.0, le=1.0)


# ---- Notes ------------------------------------------------------------------


class NotesScalarsUpdate(_Strict):
    """PUT body for `/api/.../notes`. PATCH semantics: only fields the
    client explicitly sends are updated; absent fields keep their stored
    value. Pre-fix, `label` defaulted to `""` and `score` defaulted to
    `None`, so a partial PUT silently clobbered both fields with
    Pydantic's defaults — saving `{label: "j6"}` would wipe a previously
    saved score. The route uses `model_dump(exclude_unset=True)` to
    forward only the explicit fields; the service merges under the
    workspace lock.

    Comments-in-body are silently ignored (clients append/delete
    comments via the dedicated endpoints).
    """

    label: str | None = Field(default=None, max_length=_LABEL_MAX)
    score: float | None = None

    # Allow `comments` in the body for backwards compat — see
    # api.py:api_put_run_notes_scoped — but the field is dropped on parse
    # because it's not declared here and `extra="ignore"`.


class NotesCommentAppend(_Strict):
    """POST body for `/api/.../notes/comments`."""

    ts_ns: int
    author: str
    body: str = Field(max_length=_COMMENT_BODY_MAX)


# ---- UI commands (player piano) ---------------------------------------------
#
# An external driver (the mcp_control MCP server, or any HTTP caller with the
# launch gate enabled) pushes navigation/view commands through a single
# `/ws/ui` channel. Each open dashboard tab applies them through the
# existing `ui` setters in `web/src/lib/stores/ui.svelte.ts`. Commands are
# transient — never written to JSONL or workspace.json — so the channel
# has no ring buffer and no resume protocol; reconnecting clients just
# pick up commands from that point forward.


class UINavigatePayload(_Strict):
    workspace: str | None = None
    session_id: str | None = None
    run_id: str | None = None


class UISetViewPayload(_Strict):
    mode: Literal["timeline", "prompts", "docs"]


class UISetWorkspacePayload(_Strict):
    workspace: str


class UISetComparePayload(_Strict):
    workspace: str
    prompt_id: str
    version_a: str
    version_b: str


class UISetActivePromptPayload(_Strict):
    workspace: str | None = None
    prompt_id: str
    version_id: str | None = None


# Narration verbs — let the LLM walk a run turn-by-turn for the user.


class UIScrubToPayload(_Strict):
    t: int  # absolute ns wall-clock — same scale as event.ts_ns. The
    # frontend setter clamps to the focused run's domain.


class UIFocusEventPayload(_Strict):
    event_id: str


class UISetPlayingPayload(_Strict):
    playing: bool


# Tab + dialog verbs — the surfaces the player-piano channel was
# previously blind to (sidebar tab, version-detail tab, the dialog
# flags). Promoting these gives the LLM-driver the same reach the
# user has when clicking around manually.


class UISetSidebarTabPayload(_Strict):
    tab: Literal["runs", "library"]


class UISetVdTabPayload(_Strict):
    tab: Literal["body", "runs", "diff", "iterations"]


# Named dialogs the driver can open/close. Keep this list narrow —
# adding a new dialog name is a one-line schema change. Includes only
# the dialogs that map cleanly to a `ui.*Open` boolean.
_DialogName = Literal["launcher", "wizard", "new_workspace", "mobile_nav"]


class UIOpenDialogPayload(_Strict):
    dialog: _DialogName


class UICloseDialogPayload(_Strict):
    dialog: _DialogName


class UINavigateCommand(_Strict):
    type: Literal["navigate"]
    payload: UINavigatePayload


class UISetViewCommand(_Strict):
    type: Literal["set_view"]
    payload: UISetViewPayload


class UISetWorkspaceCommand(_Strict):
    type: Literal["set_workspace"]
    payload: UISetWorkspacePayload


class UISetCompareCommand(_Strict):
    type: Literal["set_compare"]
    payload: UISetComparePayload


class UISetActivePromptCommand(_Strict):
    type: Literal["set_active_prompt"]
    payload: UISetActivePromptPayload


class UIScrubToCommand(_Strict):
    type: Literal["scrub_to"]
    payload: UIScrubToPayload


class UIFocusEventCommand(_Strict):
    type: Literal["focus_event"]
    payload: UIFocusEventPayload


class UISetPlayingCommand(_Strict):
    type: Literal["set_playing"]
    payload: UISetPlayingPayload


class UISetSidebarTabCommand(_Strict):
    type: Literal["set_sidebar_tab"]
    payload: UISetSidebarTabPayload


class UISetVdTabCommand(_Strict):
    type: Literal["set_vd_tab"]
    payload: UISetVdTabPayload


class UIOpenDialogCommand(_Strict):
    type: Literal["open_dialog"]
    payload: UIOpenDialogPayload


class UICloseDialogCommand(_Strict):
    type: Literal["close_dialog"]
    payload: UICloseDialogPayload


# Tagged union: FastAPI parses `{"type": "navigate", "payload": {...}}` etc.
UICommand = Annotated[
    UINavigateCommand
    | UISetViewCommand
    | UISetWorkspaceCommand
    | UISetCompareCommand
    | UISetActivePromptCommand
    | UIScrubToCommand
    | UIFocusEventCommand
    | UISetPlayingCommand
    | UISetSidebarTabCommand
    | UISetVdTabCommand
    | UIOpenDialogCommand
    | UICloseDialogCommand,
    Field(discriminator="type"),
]


__all__ = [
    "AgentCreate",
    "AgentPatch",
    "CoachPromptCreate",
    "LaunchRequest",
    "LoopStartRequest",
    "NotesCommentAppend",
    "NotesScalarsUpdate",
    "PromptSave",
    "TargetPromptCreate",
    "UICommand",
    "UINavigateCommand",
    "UINavigatePayload",
    "UISetActivePromptCommand",
    "UISetActivePromptPayload",
    "UISetCompareCommand",
    "UISetComparePayload",
    "UISetViewCommand",
    "UISetViewPayload",
    "UISetWorkspaceCommand",
    "UISetWorkspacePayload",
    "WorkspaceCreate",
    "WorkspaceUpdate",
]
