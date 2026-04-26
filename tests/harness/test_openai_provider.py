"""Tests for the OpenAI provider. NEVER hits the real API.

Every test injects a _MockClient via the client= constructor arg, so the real
openai.AsyncOpenAI() constructor is never called and no API key is ever read.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest
from cube import scramble, solve
from harness.budget import Budget
from harness.providers.openai import OpenAIProvider
from harness.runner import RunConfig, Runner

from .conftest import in_process_mcp_session

pytestmark = pytest.mark.anyio


class _MockChatCompletions:
    def __init__(self, scripted: list[Any]):
        self._scripted = list(scripted)
        self.calls: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        return self._scripted.pop(0)


class _MockClient:
    def __init__(self, scripted: list[Any]):
        self.completions = _MockChatCompletions(scripted)
        self.chat = SimpleNamespace(completions=self.completions)


def _mk_response(
    *,
    text: str | None = None,
    tool_calls: list[dict[str, Any]] | None = None,
    finish_reason: str = "stop",
    prompt_tokens: int = 11,
    completion_tokens: int = 7,
) -> SimpleNamespace:
    """Build a SimpleNamespace shaped like an openai ChatCompletion."""
    tcs = []
    for tc in tool_calls or []:
        tcs.append(
            SimpleNamespace(
                id=tc["id"],
                type="function",
                function=SimpleNamespace(
                    name=tc["name"],
                    arguments=json.dumps(tc.get("args", {})),
                ),
            )
        )
    message = SimpleNamespace(content=text, tool_calls=tcs or None)
    choice = SimpleNamespace(message=message, finish_reason=finish_reason)
    usage = SimpleNamespace(prompt_tokens=prompt_tokens, completion_tokens=completion_tokens)
    return SimpleNamespace(choices=[choice], usage=usage)


async def test_translation_text_only():
    client = _MockClient([_mk_response(text="hello", finish_reason="stop")])
    p = OpenAIProvider(model="gpt-4o-mini", client=client)
    resp = await p.query("sys", [{"role": "user", "content": "hi"}], [])
    assert resp.text == "hello"
    assert resp.tool_calls == []
    assert resp.stop_reason == "end_turn"


async def test_translation_tool_calls():
    client = _MockClient(
        [
            _mk_response(
                tool_calls=[{"id": "call_1", "name": "get_state", "args": {"x": 1}}],
                finish_reason="tool_calls",
            )
        ]
    )
    p = OpenAIProvider(model="gpt-4o-mini", client=client)
    resp = await p.query("sys", [{"role": "user", "content": "hi"}], [])
    assert resp.tool_calls == [{"name": "get_state", "args": {"x": 1}, "id": "call_1"}]
    assert resp.stop_reason == "tool_use"


async def test_translation_parallel_tool_calls():
    client = _MockClient(
        [
            _mk_response(
                tool_calls=[
                    {"id": "c1", "name": "a", "args": {}},
                    {"id": "c2", "name": "b", "args": {"y": 2}},
                ],
                finish_reason="tool_calls",
            )
        ]
    )
    p = OpenAIProvider(model="gpt-4o-mini", client=client)
    resp = await p.query("sys", [{"role": "user", "content": "hi"}], [])
    assert len(resp.tool_calls) == 2
    assert resp.tool_calls[0]["id"] == "c1"
    assert resp.tool_calls[1]["args"] == {"y": 2}


async def test_translation_max_tokens():
    client = _MockClient([_mk_response(text="trunc", finish_reason="length")])
    p = OpenAIProvider(model="gpt-4o-mini", client=client)
    resp = await p.query("sys", [{"role": "user", "content": "hi"}], [])
    assert resp.stop_reason == "max_tokens"


async def test_translation_unknown_finish_reason_passthrough():
    client = _MockClient([_mk_response(text="x", finish_reason="content_filter")])
    p = OpenAIProvider(model="gpt-4o-mini", client=client)
    resp = await p.query("sys", [{"role": "user", "content": "hi"}], [])
    assert resp.stop_reason == "content_filter"


async def test_message_history_conversion():
    client = _MockClient([_mk_response(text="ok")])
    p = OpenAIProvider(model="gpt-4o-mini", client=client)

    history = [
        {"role": "user", "content": "do thing"},
        {
            "role": "assistant",
            "content": [
                {"type": "text", "text": "calling tool"},
                {"type": "tool_use", "id": "call_a", "name": "get_state", "input": {"k": "v"}},
            ],
        },
        {
            "role": "user",
            "content": [
                {
                    "type": "tool_result",
                    "tool_use_id": "call_a",
                    "content": '{"facelet":"AAA"}',
                }
            ],
        },
    ]
    await p.query("the system", history, [])
    sent = client.completions.calls[0]["messages"]

    assert sent[0] == {"role": "system", "content": "the system"}
    assert sent[1] == {"role": "user", "content": "do thing"}
    asst = sent[2]
    assert asst["role"] == "assistant"
    assert asst["content"] == "calling tool"
    assert asst["tool_calls"][0]["id"] == "call_a"
    assert asst["tool_calls"][0]["type"] == "function"
    assert asst["tool_calls"][0]["function"]["name"] == "get_state"
    assert json.loads(asst["tool_calls"][0]["function"]["arguments"]) == {"k": "v"}
    tool_msg = sent[3]
    assert tool_msg == {
        "role": "tool",
        "tool_call_id": "call_a",
        "content": '{"facelet":"AAA"}',
    }


async def test_tool_def_conversion():
    client = _MockClient([_mk_response(text="ok")])
    p = OpenAIProvider(model="gpt-4o-mini", client=client)
    tools = [
        {
            "name": "apply_moves",
            "description": "apply",
            "input_schema": {
                "type": "object",
                "properties": {"moves": {"type": "string"}},
                "required": ["moves"],
            },
        }
    ]
    await p.query("sys", [{"role": "user", "content": "go"}], tools)
    sent_tools = client.completions.calls[0]["tools"]
    assert sent_tools == [
        {
            "type": "function",
            "function": {
                "name": "apply_moves",
                "description": "apply",
                "parameters": {
                    "type": "object",
                    "properties": {"moves": {"type": "string"}},
                    "required": ["moves"],
                },
            },
        }
    ]
    assert client.completions.calls[0]["tool_choice"] == "auto"


async def test_token_usage_recorded():
    client = _MockClient([_mk_response(text="x", prompt_tokens=123, completion_tokens=45)])
    p = OpenAIProvider(model="gpt-4o-mini", client=client)
    resp = await p.query("sys", [{"role": "user", "content": "hi"}], [])
    assert resp.in_tokens == 123
    assert resp.out_tokens == 45


async def test_full_run_with_mock_solves():
    """Drive the real Runner with a mock OpenAI client that solves the cube."""
    seed = 7
    length = 8
    state, _ = scramble(seed=seed, length=length)
    hint = solve(state)

    scripted = [
        _mk_response(
            tool_calls=[
                {"id": "c1", "name": "scramble", "args": {"length": length, "seed": seed}}
            ],
            finish_reason="tool_calls",
        ),
        _mk_response(
            tool_calls=[{"id": "c2", "name": "apply_moves", "args": {"moves": hint}}],
            finish_reason="tool_calls",
        ),
        _mk_response(text="done", finish_reason="stop"),
    ]
    client = _MockClient(scripted)
    provider = OpenAIProvider(model="gpt-4o-mini", client=client)
    runner = Runner(budget=Budget(cap_usd=1.0))
    cfg = RunConfig(provider=provider, max_turns=10, pricing_key="gpt-4o-mini")
    async with in_process_mcp_session() as session:
        result = await runner.run(cfg, session)
    assert result.is_solved is True
    assert result.status == "solved"


async def test_reasoning_content_populates_thinking():
    message = SimpleNamespace(content="answer", tool_calls=None, reasoning_content="step 1: think")
    choice = SimpleNamespace(message=message, finish_reason="stop")
    usage = SimpleNamespace(prompt_tokens=1, completion_tokens=1)
    response = SimpleNamespace(choices=[choice], usage=usage)
    client = _MockClient([response])
    p = OpenAIProvider(model="gpt-5", client=client)
    resp = await p.query("sys", [{"role": "user", "content": "hi"}], [])
    assert resp.thinking == "step 1: think"


async def test_no_reasoning_field_yields_empty_thinking():
    client = _MockClient([_mk_response(text="ok")])
    p = OpenAIProvider(model="gpt-4o-mini", client=client)
    resp = await p.query("sys", [{"role": "user", "content": "hi"}], [])
    assert resp.thinking == ""


async def test_reasoning_list_of_blocks_extracts_text():
    """SDK may return reasoning_content as a list of structured blocks; we
    must join their text rather than str()-ing the list."""
    blocks = [
        {"type": "thinking", "text": "a"},
        {"type": "thinking", "text": "b"},
    ]
    message = SimpleNamespace(content="answer", tool_calls=None, reasoning_content=blocks)
    choice = SimpleNamespace(message=message, finish_reason="stop")
    usage = SimpleNamespace(prompt_tokens=1, completion_tokens=1)
    response = SimpleNamespace(choices=[choice], usage=usage)
    client = _MockClient([response])
    p = OpenAIProvider(model="gpt-5", client=client)
    resp = await p.query("sys", [{"role": "user", "content": "hi"}], [])
    assert resp.thinking == "a\nb"
    assert "[{" not in resp.thinking
    assert "type" not in resp.thinking


async def test_thinking_capped_at_provider_layer():
    from observe.writer import _MAX_THINKING_BYTES

    huge = "x" * 200_000
    message = SimpleNamespace(content="ok", tool_calls=None, reasoning_content=huge)
    choice = SimpleNamespace(message=message, finish_reason="stop")
    usage = SimpleNamespace(prompt_tokens=1, completion_tokens=1)
    response = SimpleNamespace(choices=[choice], usage=usage)
    client = _MockClient([response])
    p = OpenAIProvider(model="gpt-5", client=client)
    resp = await p.query("sys", [{"role": "user", "content": "hi"}], [])
    assert len(resp.thinking) <= _MAX_THINKING_BYTES
