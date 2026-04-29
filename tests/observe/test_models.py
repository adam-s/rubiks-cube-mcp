import pytest
from observe.models import (
    Pricing,
    all_models,
    capabilities,
    load_models,
    pricing_for,
    resolve_alias,
)


def test_load_models_round_trip():
    models = load_models()
    ids = list(models)
    assert ids == ["gpt-4o-mini", "gpt-5", "claude-haiku-4-5", "claude-opus-4-7", "fake"]


def test_all_models_preserves_yaml_order():
    assert [m.id for m in all_models()] == [
        "gpt-4o-mini",
        "gpt-5",
        "claude-haiku-4-5",
        "claude-opus-4-7",
        "fake",
    ]


def test_alias_resolution():
    assert resolve_alias("haiku") == "claude-haiku-4-5"
    assert resolve_alias("mini") == "gpt-4o-mini"
    assert resolve_alias("opus") == "claude-opus-4-7"
    # canonical id resolves to itself
    assert resolve_alias("gpt-5") == "gpt-5"


def test_unknown_alias_raises():
    with pytest.raises(KeyError):
        resolve_alias("does-not-exist")


def test_fake_pricing_zero():
    assert pricing_for("fake") == Pricing(0.0, 0.0, None)


def test_capabilities_thinking_flags():
    assert capabilities("gpt-4o-mini").thinking is False
    assert capabilities("gpt-5").thinking is True
    assert capabilities("claude-opus-4-7").thinking is True
    assert capabilities("claude-haiku-4-5").thinking is True


def test_pricing_values_match_yaml():
    p = pricing_for("claude-opus-4-7")
    assert p == Pricing(15.00, 75.00, 1.50)


def test_capability_string_false_rejected(tmp_path):
    yaml_text = """
models:
  - id: m1
    family: f
    display_name: M1
    aliases: []
    pricing: {input_per_million_usd: 1.0, output_per_million_usd: 2.0}
    capabilities:
      text: true
      thinking: "false"
      streaming: true
      parallel_tools: false
      structured_output: false
      cache_input: false
    series_color: "#000"
"""
    p = tmp_path / "m.yaml"
    p.write_text(yaml_text)
    load_models.cache_clear()
    with pytest.raises(ValueError, match="must be a YAML bool"):
        load_models(p)
    load_models.cache_clear()


def test_alias_collision_rejected(tmp_path, monkeypatch):
    yaml_text = """
models:
  - id: m1
    family: f
    display_name: M1
    aliases: [shared]
    pricing: {input_per_million_usd: 1.0, output_per_million_usd: 2.0}
    capabilities: {text: true, thinking: false, streaming: true, parallel_tools: false, structured_output: false, cache_input: false}
    series_color: "#000"
  - id: m2
    family: f
    display_name: M2
    aliases: [shared]
    pricing: {input_per_million_usd: 1.0, output_per_million_usd: 2.0}
    capabilities: {text: true, thinking: false, streaming: true, parallel_tools: false, structured_output: false, cache_input: false}
    series_color: "#111"
"""
    p = tmp_path / "m.yaml"
    p.write_text(yaml_text)
    from observe import models as models_mod

    load_models.cache_clear()
    custom = load_models(p)
    monkeypatch.setattr(models_mod, "load_models", lambda: custom)
    with pytest.raises(ValueError, match="alias collision"):
        models_mod.resolve_alias("shared")
    load_models.cache_clear()
