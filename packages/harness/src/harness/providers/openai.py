"""OpenAI provider.

Translates the runner's Anthropic-shaped messages/tools to OpenAI's
chat-completions format and back. The runner code is the source of truth for
shape; this module is purely an adapter.

The constructor accepts an optional `client=` so tests can inject a mock
without touching the real SDK or network.
"""

from __future__ import annotations

import inspect
import json
from typing import Any

from observe.writer import _MAX_THINKING_BYTES

from harness.providers import ProviderResponse

_FINISH_REASON_MAP = {
    "stop": "end_turn",
    "tool_calls": "tool_use",
    "length": "max_tokens",
}


def _convert_tools(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Anthropic tool defs -> OpenAI function-calling tool defs."""
    out: list[dict[str, Any]] = []
    for t in tools:
        out.append(
            {
                "type": "function",
                "function": {
                    "name": t["name"],
                    "description": t.get("description", ""),
                    "parameters": t.get("input_schema", {"type": "object", "properties": {}}),
                },
            }
        )
    return out


def _convert_messages(system: str, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Anthropic content-block history -> OpenAI flat messages."""
    out: list[dict[str, Any]] = [{"role": "system", "content": system}]
    for msg in messages:
        role = msg["role"]
        content = msg["content"]

        if role == "user":
            if isinstance(content, str):
                out.append({"role": "user", "content": content})
                continue
            text_parts: list[str] = []
            tool_msgs: list[dict[str, Any]] = []
            for block in content:
                btype = block.get("type")
                if btype == "tool_result":
                    raw = block.get("content", "")
                    if not isinstance(raw, str):
                        raw = json.dumps(raw, separators=(",", ":"))
                    tool_msgs.append(
                        {
                            "role": "tool",
                            "tool_call_id": block["tool_use_id"],
                            "content": raw,
                        }
                    )
                elif btype == "text":
                    text_parts.append(block.get("text", ""))
            if text_parts:
                out.append({"role": "user", "content": "\n".join(text_parts)})
            out.extend(tool_msgs)

        elif role == "assistant":
            if isinstance(content, str):
                out.append({"role": "assistant", "content": content})
                continue
            text_parts = []
            tool_calls: list[dict[str, Any]] = []
            for block in content:
                btype = block.get("type")
                if btype == "text":
                    text_parts.append(block.get("text", ""))
                elif btype == "tool_use":
                    tool_calls.append(
                        {
                            "id": block["id"],
                            "type": "function",
                            "function": {
                                "name": block["name"],
                                "arguments": json.dumps(block.get("input", {})),
                            },
                        }
                    )
            entry: dict[str, Any] = {"role": "assistant"}
            entry["content"] = "\n".join(text_parts) if text_parts else None
            if tool_calls:
                entry["tool_calls"] = tool_calls
            out.append(entry)

    return out


def _normalize_thinking(raw: Any) -> str:
    """SDK reasoning shape varies: plain string, list of dicts with `text`, or
    arbitrary dicts. Never bare-`str()` a list — that yields a literal
    "[{'type':...}]" repr in the JSONL."""
    if isinstance(raw, str):
        return raw
    if isinstance(raw, list):
        parts: list[str] = []
        for item in raw:
            if isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
            elif isinstance(item, str):
                parts.append(item)
            else:
                parts.append(json.dumps(item, sort_keys=True, default=str))
        return "\n".join(parts)
    if raw is None:
        return ""
    return str(raw)


def _convert_response(response: Any) -> ProviderResponse:
    choice = response.choices[0]
    msg = choice.message
    text = getattr(msg, "content", None)
    raw_tool_calls = getattr(msg, "tool_calls", None) or []
    tool_calls: list[dict[str, Any]] = []
    for tc in raw_tool_calls:
        try:
            args = json.loads(tc.function.arguments or "{}")
        except (json.JSONDecodeError, TypeError):
            args = {}
        tool_calls.append({"name": tc.function.name, "args": args, "id": tc.id})

    finish = getattr(choice, "finish_reason", "stop") or "stop"
    stop_reason = _FINISH_REASON_MAP.get(finish, finish)

    usage = getattr(response, "usage", None)
    in_tokens = int(getattr(usage, "prompt_tokens", 0) or 0) if usage else 0
    out_tokens = int(getattr(usage, "completion_tokens", 0) or 0) if usage else 0

    raw_thinking = getattr(msg, "reasoning_content", None) or getattr(msg, "reasoning", None) or ""
    thinking = _normalize_thinking(raw_thinking)
    if len(thinking) > _MAX_THINKING_BYTES:
        thinking = thinking[:_MAX_THINKING_BYTES]

    return ProviderResponse(
        text=text,
        tool_calls=tool_calls,
        stop_reason=stop_reason,
        in_tokens=in_tokens,
        out_tokens=out_tokens,
        thinking=thinking,
    )


class OpenAIProvider:
    """OpenAI chat-completions Provider. Pass `client=` to inject a mock.

    Mocks may expose either a sync or an async `chat.completions.create`; we
    detect which at call time and await as needed.
    """

    name = "openai"

    def __init__(self, model: str, client: Any | None = None, max_tokens: int = 512):
        self.model = model
        self._max_tokens = max_tokens
        if client is not None:
            self._client = client
        else:
            import openai

            self._client = openai.AsyncOpenAI()  # picks up OPENAI_API_KEY from env

    async def query(
        self,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> ProviderResponse:
        oai_messages = _convert_messages(system, messages)
        oai_tools = _convert_tools(tools)
        response = self._client.chat.completions.create(
            model=self.model,
            messages=oai_messages,
            tools=oai_tools,
            tool_choice="auto",
            max_tokens=self._max_tokens,
        )
        if inspect.isawaitable(response):
            response = await response
        return _convert_response(response)


__all__ = ["OpenAIProvider"]
