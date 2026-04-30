"""Versioned prompt artifacts.

One JSON file per prompt id under `<workspace>/prompts/<id>.json`. The file
stores the full version chain so reading a prompt is a single read. Body
diffs append a new version with `version=prev+1` and `parent_version_id=
prev.id`; identical bodies are idempotent and return the head.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from observe._io import atomic_write_json, from_doc, new_id
from observe.locks import workspace_write_lock
from observe.paths import workspace_dir


def prompts_dir(workspace: str) -> Path:
    p = workspace_dir(workspace) / "prompts"
    p.mkdir(parents=True, exist_ok=True)
    return p


@dataclass(frozen=True)
class PromptVersion:
    id: str
    name: str
    body: str
    variables: list[str] = field(default_factory=list)
    version: int = 1
    parent_version_id: str | None = None
    created_ns: int = 0


@dataclass(frozen=True)
class Prompt:
    id: str
    name: str
    head_version_id: str
    versions: list[PromptVersion] = field(default_factory=list)

    @property
    def head(self) -> PromptVersion:
        # Two failure modes worth distinguishing:
        # (1) `versions` is empty — file is malformed; raise so callers
        #     don't silently render an empty body. The list endpoint
        #     already skips JSONDecodeErrors; surfacing this lets the
        #     route layer 500 cleanly instead of IndexError'ing.
        # (2) `head_version_id` doesn't match any version — also a file
        #     consistency error, but recoverable: fall back to the
        #     newest version and log so the disk record can be repaired.
        if not self.versions:
            raise ValueError(
                f"prompt {self.id!r} has no versions — record is malformed"
            )
        for v in self.versions:
            if v.id == self.head_version_id:
                return v
        # Mismatched head_version_id: log via stderr (no observe import
        # at this layer to keep the dataclass dep-free) and fall back to
        # the highest-version record. The fallback is a soft self-heal,
        # not silent — readers see a warning on every access.
        import sys as _sys
        print(
            f"WARN prompt {self.id!r} head_version_id={self.head_version_id!r} "
            f"matches no version; falling back to newest "
            f"(v{self.versions[-1].version})",
            file=_sys.stderr,
        )
        return self.versions[-1]


def _path(workspace: str, prompt_id: str) -> Path:
    return prompts_dir(workspace) / f"{prompt_id}.json"


def _doc_to_prompt(doc: dict[str, Any]) -> Prompt:
    versions = [from_doc(PromptVersion, v) for v in doc.get("versions", [])]
    return Prompt(
        id=doc["id"],
        name=doc.get("name") or (versions[-1].name if versions else ""),
        head_version_id=doc["head_version_id"],
        versions=versions,
    )


def get_version(workspace: str, prompt_id: str, version_id: str) -> PromptVersion:
    """Walk the version chain for a single version. Used by control plane."""
    prompt = PromptStore().get(prompt_id, workspace=workspace)
    for v in prompt.versions:
        if v.id == version_id:
            return v
    raise FileNotFoundError(f"prompt version not found: {prompt_id}/{version_id}")


class PromptStore:
    """AssetStore for versioned prompt artifacts.

    `put(prompt, workspace=...)` creates or version-bumps. The asset's head
    version (i.e. `prompt.versions[-1]` or the version pointed to by
    `head_version_id`) describes the desired state:

    - If `prompt.id` is empty/None: mint a new prompt at version 1.
    - If `prompt.id` exists and head body+name match the on-disk head:
      idempotent (returns the on-disk Prompt).
    - Otherwise: append a new version with parent set to the previous head.
    """

    def list(self, *, workspace: str | None = None) -> list[dict[str, Any]]:
        assert workspace is not None, "workspace required"
        out: list[dict[str, Any]] = []
        for f in prompts_dir(workspace).glob("*.json"):
            try:
                doc = json.loads(f.read_text("utf-8"))
            except json.JSONDecodeError:
                continue
            try:
                prompt = _doc_to_prompt(doc)
                head = prompt.head
            except (KeyError, ValueError):
                # Malformed record (missing required field, empty
                # versions list). Skip rather than 500 the whole list —
                # a single corrupted file shouldn't blind the user to
                # their other prompts.
                continue
            out.append(
                {
                    "id": prompt.id,
                    "name": prompt.name,
                    "head_version_id": prompt.head_version_id,
                    "version": head.version,
                    "n_versions": len(prompt.versions),
                    "created_ns": head.created_ns,
                }
            )
        out.sort(key=lambda d: d.get("created_ns") or 0, reverse=True)
        return out

    def get(self, asset_id: str, *, workspace: str | None = None) -> Prompt:
        assert workspace is not None, "workspace required"
        p = _path(workspace, asset_id)
        if not p.exists():
            raise FileNotFoundError(f"prompt not found: {workspace}/{asset_id}")
        return _doc_to_prompt(json.loads(p.read_text("utf-8")))

    def put(self, asset: Prompt, *, workspace: str | None = None) -> Prompt:
        assert workspace is not None, "workspace required"
        # Extract desired head from the input asset.
        if not asset.versions:
            raise ValueError("PromptStore.put: asset must contain at least one version")
        desired = asset.head
        name = asset.name or desired.name
        body = desired.body
        variables = list(desired.variables)
        now = time.time_ns()

        # Workspace-wide lock serializes against concurrent puts on this and
        # other prompts/agents/notes under the same workspace, plus workspace
        # delete. Without it, two concurrent version-appends both read the
        # pre-write file and one append silently wins.
        with workspace_write_lock(workspace):
            # New prompt path: mint ids, write doc.
            if not asset.id:
                pid = new_id()
                version_id = new_id()
                head = PromptVersion(
                    id=version_id,
                    name=name,
                    body=body,
                    variables=variables,
                    version=1,
                    parent_version_id=None,
                    created_ns=now,
                )
                doc = {
                    "id": pid,
                    "name": name,
                    "head_version_id": version_id,
                    "versions": [asdict(head)],
                }
                atomic_write_json(_path(workspace, pid), doc)
                return _doc_to_prompt(doc)

            # Existing prompt: load, idempotency check, append on body/name change.
            path = _path(workspace, asset.id)
            if not path.exists():
                raise FileNotFoundError(f"prompt not found: {workspace}/{asset.id}")
            doc = json.loads(path.read_text("utf-8"))
            versions = doc.get("versions", [])
            head_id = doc.get("head_version_id")
            head_dict = next((v for v in versions if v.get("id") == head_id), versions[-1])
            if body == head_dict.get("body") and name == head_dict.get("name"):
                return _doc_to_prompt(doc)

            new_version_id = new_id()
            new_head = PromptVersion(
                id=new_version_id,
                name=name,
                body=body,
                variables=variables,
                version=int(head_dict.get("version", 0)) + 1,
                parent_version_id=head_id,
                created_ns=now,
            )
            versions.append(asdict(new_head))
            doc["versions"] = versions
            doc["head_version_id"] = new_version_id
            doc["name"] = name
            atomic_write_json(path, doc)
            return _doc_to_prompt(doc)

    def delete(self, asset_id: str, *, workspace: str | None = None) -> None:
        assert workspace is not None, "workspace required"
        with workspace_write_lock(workspace):
            p = _path(workspace, asset_id)
            if p.exists():
                p.unlink()

    def exists(self, asset_id: str, *, workspace: str | None = None) -> bool:
        assert workspace is not None, "workspace required"
        return _path(workspace, asset_id).exists()


def make_prompt_input(
    *,
    id: str | None = None,
    name: str,
    body: str,
    variables: list[str] | None = None,
) -> Prompt:
    """Helper: build a Prompt input shape for PromptStore.put().

    Used by callers (api routes, tests) that have raw fields rather than a
    full Prompt dataclass. The returned Prompt has a single placeholder
    version describing the desired head; `put()` mints real ids.
    """
    placeholder_id = "__new__" if id is None else "__head__"
    placeholder = PromptVersion(
        id=placeholder_id,
        name=name,
        body=body,
        variables=list(variables or []),
    )
    return Prompt(
        id=id or "",
        name=name,
        head_version_id=placeholder_id,
        versions=[placeholder],
    )


__all__ = [
    "Prompt",
    "PromptVersion",
    "PromptStore",
    "prompts_dir",
    "get_version",
    "make_prompt_input",
]
