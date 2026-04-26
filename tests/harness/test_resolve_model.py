import pytest
from harness.__main__ import _resolve_model


def test_haiku_alias_resolves_via_yaml():
    assert _resolve_model("openai", "haiku") == "claude-haiku-4-5"


def test_mini_alias_resolves_via_yaml():
    assert _resolve_model("openai", "mini") == "gpt-4o-mini"


def test_provider_default_used_when_model_none():
    assert _resolve_model("openai", None) == "gpt-4o-mini"
    assert _resolve_model("claude", None) == "claude-haiku-4-5"
    assert _resolve_model("fake", None) == "fake"


def test_unknown_model_raises():
    with pytest.raises(KeyError):
        _resolve_model("openai", "totally-unknown")
