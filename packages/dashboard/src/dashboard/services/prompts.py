"""Prompt service.

Wraps `observe.prompts.PromptStore` and adds the "name required for new
prompts; inherit from stored doc when updating an existing id" rule that
today lives in the route.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from observe.prompts import Prompt, PromptStore, make_prompt_input


class PromptNotFound(Exception):
    pass


class PromptValidationError(ValueError):
    pass


class PromptService:
    def __init__(self, store: PromptStore | None = None) -> None:
        self.store = store or PromptStore()

    def list(self, workspace: str) -> list[dict[str, Any]]:
        return self.store.list(workspace=workspace)

    def get(self, workspace: str, prompt_id: str) -> Prompt:
        try:
            return self.store.get(prompt_id, workspace=workspace)
        except FileNotFoundError as e:
            raise PromptNotFound(str(e)) from e

    def save(
        self,
        workspace: str,
        *,
        prompt_id: str | None,
        name: str | None,
        body: str,
        variables: list[str] | None = None,
        tags: list[str] | None = None,
    ) -> Prompt:
        """Append a new version, or mint a new prompt. Inherits name from
        the stored doc when updating an existing prompt without a new
        name (the +New version flow).
        """
        if not name:
            if not prompt_id:
                raise PromptValidationError("name required for new prompts")
            existing = self.get(workspace, prompt_id)
            name = existing.name
        return self.store.put(
            make_prompt_input(
                id=prompt_id,
                name=name,
                body=body,
                variables=variables,
                tags=tags,
            ),
            workspace=workspace,
        )

    def delete(self, workspace: str, prompt_id: str) -> None:
        if not self.store.exists(prompt_id, workspace=workspace):
            raise PromptNotFound(f"prompt not found: {prompt_id}")
        self.store.delete(prompt_id, workspace=workspace)

    @staticmethod
    def to_dict(prompt: Prompt) -> dict[str, Any]:
        return {
            "id": prompt.id,
            "name": prompt.name,
            "head_version_id": prompt.head_version_id,
            "versions": [asdict(v) for v in prompt.versions],
        }


__all__ = ["PromptNotFound", "PromptService", "PromptValidationError"]
