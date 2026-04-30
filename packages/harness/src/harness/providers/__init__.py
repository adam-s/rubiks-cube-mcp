"""Provider protocol shared by fake + real providers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class ProviderResponse:
    """One assistant turn from a provider.

    Mirrors Anthropic's response shape: optional text, zero or more tool calls,
    a stop_reason, and token counts for budget accounting.

    `text_chunks` is the optional streaming-replay payload: an ordered
    list of partial-text deltas a provider captured while the response
    streamed in. Concatenated, it equals `text`. Empty for providers
    that don't (yet) stream — the dashboard treats absence as "respond
    arrived in one shot." Storing the chunks (rather than only the
    final concatenated `text`) lets the dashboard replay
    "the model wrote like this" — the same thing a user would see if
    they were watching live.
    """

    text: str | None = None
    text_chunks: list[str] = field(default_factory=list)
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    stop_reason: str = "end_turn"  # "end_turn" | "tool_use" | "max_tokens"
    in_tokens: int = 0
    out_tokens: int = 0
    thinking: str = ""


class Provider(Protocol):
    name: str

    async def query(
        self,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> ProviderResponse: ...


__all__ = ["Provider", "ProviderResponse"]
