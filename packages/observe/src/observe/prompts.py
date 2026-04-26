"""Versioned prompt artifacts.

One JSON file per prompt id under `<workspace>/prompts/<id>.json`. The file
stores the full version chain so reading a prompt is a single read. Body
diffs append a new version with `version=prev+1` and `parent_version_id=
prev.id`; identical bodies are idempotent and return the head.
"""

from __future__ import annotations

import json
import secrets
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from observe.paths import workspace_dir


def prompts_dir(workspace: str) -> Path:
    p = workspace_dir(workspace) / "prompts"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _new_id() -> str:
    return f"{int(time.time())}-{secrets.token_hex(8)}"


@dataclass(frozen=True)
class PromptVersion:
    id: str
    name: str
    body: str
    variables: list[str] = field(default_factory=list)
    version: int = 1
    parent_version_id: str | None = None
    created_ns: int = 0
    tags: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Prompt:
    id: str
    name: str
    head_version_id: str
    versions: list[PromptVersion] = field(default_factory=list)

    @property
    def head(self) -> PromptVersion:
        for v in self.versions:
            if v.id == self.head_version_id:
                return v
        return self.versions[-1]


def _path(workspace: str, prompt_id: str) -> Path:
    return prompts_dir(workspace) / f"{prompt_id}.json"


def _load_doc(workspace: str, prompt_id: str) -> dict[str, Any] | None:
    p = _path(workspace, prompt_id)
    if not p.exists():
        return None
    return json.loads(p.read_text("utf-8"))


def _store_doc(workspace: str, prompt_id: str, doc: dict[str, Any]) -> None:
    _path(workspace, prompt_id).write_text(
        json.dumps(doc, separators=(",", ":")), encoding="utf-8"
    )


def _doc_to_prompt(doc: dict[str, Any]) -> Prompt:
    versions = [PromptVersion(**v) for v in doc.get("versions", [])]
    return Prompt(
        id=doc["id"],
        name=doc.get("name") or (versions[-1].name if versions else ""),
        head_version_id=doc["head_version_id"],
        versions=versions,
    )


def list_prompts(workspace: str) -> list[dict[str, Any]]:
    pdir = prompts_dir(workspace)
    out: list[dict[str, Any]] = []
    for f in pdir.glob("*.json"):
        try:
            doc = json.loads(f.read_text("utf-8"))
        except json.JSONDecodeError:
            continue
        prompt = _doc_to_prompt(doc)
        head = prompt.head
        out.append(
            {
                "id": prompt.id,
                "name": prompt.name,
                "head_version_id": prompt.head_version_id,
                "version": head.version,
                "tags": head.tags,
                "n_versions": len(prompt.versions),
                "created_ns": head.created_ns,
            }
        )
    out.sort(key=lambda d: d.get("created_ns") or 0, reverse=True)
    return out


def get_prompt(workspace: str, prompt_id: str) -> Prompt:
    doc = _load_doc(workspace, prompt_id)
    if doc is None:
        raise FileNotFoundError(f"prompt not found: {workspace}/{prompt_id}")
    return _doc_to_prompt(doc)


def get_version(workspace: str, prompt_id: str, version_id: str) -> PromptVersion:
    prompt = get_prompt(workspace, prompt_id)
    for v in prompt.versions:
        if v.id == version_id:
            return v
    raise FileNotFoundError(f"prompt version not found: {prompt_id}/{version_id}")


def save_prompt(
    workspace: str,
    *,
    id: str | None = None,
    name: str,
    body: str,
    variables: list[str] | None = None,
    tags: list[str] | None = None,
) -> Prompt:
    """Create or version-bump a prompt.

    - If `id` is None: mint a new prompt at version 1.
    - If `id` exists and (body, name) match the current head: idempotent.
    - Otherwise: append a new version with parent set to the previous head.
    """
    variables = list(variables or [])
    tags = list(tags or [])
    now = time.time_ns()

    if id is None:
        pid = _new_id()
        version_id = _new_id()
        version = PromptVersion(
            id=version_id,
            name=name,
            body=body,
            variables=variables,
            version=1,
            parent_version_id=None,
            created_ns=now,
            tags=tags,
        )
        doc = {
            "id": pid,
            "name": name,
            "head_version_id": version_id,
            "versions": [asdict(version)],
        }
        _store_doc(workspace, pid, doc)
        return _doc_to_prompt(doc)

    doc = _load_doc(workspace, id)
    if doc is None:
        raise FileNotFoundError(f"prompt not found: {workspace}/{id}")
    versions = doc.get("versions", [])
    head_id = doc.get("head_version_id")
    head_dict = next((v for v in versions if v.get("id") == head_id), versions[-1])
    if body == head_dict.get("body") and name == head_dict.get("name"):
        return _doc_to_prompt(doc)

    new_version_id = _new_id()
    new_head = PromptVersion(
        id=new_version_id,
        name=name,
        body=body,
        variables=variables,
        version=int(head_dict.get("version", 0)) + 1,
        parent_version_id=head_id,
        created_ns=now,
        tags=tags,
    )
    versions.append(asdict(new_head))
    doc["versions"] = versions
    doc["head_version_id"] = new_version_id
    doc["name"] = name
    _store_doc(workspace, id, doc)
    return _doc_to_prompt(doc)


__all__ = [
    "Prompt",
    "PromptVersion",
    "prompts_dir",
    "list_prompts",
    "get_prompt",
    "get_version",
    "save_prompt",
]
