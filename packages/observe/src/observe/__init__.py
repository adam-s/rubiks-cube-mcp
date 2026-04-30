"""JSONL run logger with workspace/session/run hierarchy."""

from observe import cube_docs, run_index
from observe.agents import (
    Agent,
    AgentStore,
    agents_dir,
)
from observe.debug import DEBUG, debug_path, log, log_err
from observe.models import (
    Capabilities,
    ModelInfo,
    Pricing,
    all_models,
    capabilities,
    load_models,
    pricing_for,
    resolve_alias,
)
from observe.paths import (
    data_dir,
    run_path,
    runs_dir,
    session_dir,
    workspace_dir,
    workspaces_root,
)
from observe.prompts import (
    Prompt,
    PromptStore,
    PromptVersion,
    get_version,
    make_prompt_input,
    prompts_dir,
)
from observe.reader import (
    list_runs,
    list_sessions,
    list_workspaces,
    read_events,
    summarize_run,
    summary_sidecar_path,
)
from observe.workspaces import Workspace, WorkspaceStore
from observe.writer import Run, start_run, start_session

prompt_store = PromptStore()
agent_store = AgentStore()

__all__ = [
    "Agent",
    "AgentStore",
    "Capabilities",
    "DEBUG",
    "debug_path",
    "log",
    "log_err",
    "ModelInfo",
    "Pricing",
    "Prompt",
    "PromptStore",
    "PromptVersion",
    "Run",
    "Workspace",
    "WorkspaceStore",
    "agent_store",
    "agents_dir",
    "all_models",
    "capabilities",
    "cube_docs",
    "data_dir",
    "get_version",
    "list_workspaces",
    "list_runs",
    "list_sessions",
    "load_models",
    "make_prompt_input",
    "pricing_for",
    "prompt_store",
    "workspace_dir",
    "workspaces_root",
    "prompts_dir",
    "read_events",
    "resolve_alias",
    "run_path",
    "runs_dir",
    "session_dir",
    "start_run",
    "start_session",
    "summarize_run",
    "summary_sidecar_path",
    "run_index",
]
