"""Model descriptor: single source of truth for pricing, aliases, capabilities.

Reads `packages/observe/data/models.yaml`. Every consumer (harness PRICING,
CLI alias resolution, dashboard /api/models) goes through this module.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any

import yaml

_MODELS_YAML = Path(__file__).parent.parent.parent / "data" / "models.yaml"

_ALLOWED_TOP_KEYS = {"$schema", "models"}
_ALLOWED_MODEL_KEYS = {
    "id", "family", "display_name", "aliases", "pricing",
    "capabilities", "series_color", "notes",
}
_ALLOWED_PRICING_KEYS = {
    "input_per_million_usd", "output_per_million_usd", "cached_input_per_million_usd",
}
_ALLOWED_CAP_KEYS = {
    "text", "thinking", "streaming", "parallel_tools", "structured_output", "cache_input",
}


@dataclass(frozen=True)
class Capabilities:
    text: bool
    thinking: bool
    streaming: bool
    parallel_tools: bool
    structured_output: bool
    cache_input: bool


@dataclass(frozen=True)
class Pricing:
    input_per_million_usd: float
    output_per_million_usd: float
    cached_input_per_million_usd: float | None


@dataclass(frozen=True)
class ModelInfo:
    id: str
    family: str
    display_name: str
    aliases: tuple[str, ...]
    pricing: Pricing
    capabilities: Capabilities
    series_color: str
    notes: str = ""


def _strict_keys(obj: dict[str, Any], allowed: set[str], where: str) -> None:
    extra = set(obj) - allowed
    if extra:
        raise ValueError(f"unknown keys in {where}: {sorted(extra)}")


def _parse_model(raw: dict[str, Any]) -> ModelInfo:
    _strict_keys(raw, _ALLOWED_MODEL_KEYS, f"models[{raw.get('id')!r}]")
    pr = raw["pricing"]
    _strict_keys(pr, _ALLOWED_PRICING_KEYS, f"models[{raw['id']}].pricing")
    cap = raw["capabilities"]
    _strict_keys(cap, _ALLOWED_CAP_KEYS, f"models[{raw['id']}].capabilities")
    pricing = Pricing(
        input_per_million_usd=float(pr["input_per_million_usd"]),
        output_per_million_usd=float(pr["output_per_million_usd"]),
        cached_input_per_million_usd=(
            None if pr.get("cached_input_per_million_usd") is None
            else float(pr["cached_input_per_million_usd"])
        ),
    )
    cap_kwargs: dict[str, bool] = {}
    for k in _ALLOWED_CAP_KEYS:
        v = cap[k]
        if not isinstance(v, bool):
            raise ValueError(
                f"models[{raw['id']}].capabilities.{k} must be a YAML bool, got {v!r}"
            )
        cap_kwargs[k] = v
    capabilities = Capabilities(**cap_kwargs)
    return ModelInfo(
        id=str(raw["id"]),
        family=str(raw["family"]),
        display_name=str(raw["display_name"]),
        aliases=tuple(raw.get("aliases") or ()),
        pricing=pricing,
        capabilities=capabilities,
        series_color=str(raw["series_color"]),
        notes=str(raw.get("notes") or ""),
    )


@cache
def load_models(path: Path | None = None) -> dict[str, ModelInfo]:
    p = path or _MODELS_YAML
    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"{p}: top level must be a mapping")
    _strict_keys(raw, _ALLOWED_TOP_KEYS, "top-level")
    models = raw.get("models")
    if not isinstance(models, list) or not models:
        raise ValueError(f"{p}: 'models' must be a non-empty list")
    out: dict[str, ModelInfo] = {}
    for m in models:
        info = _parse_model(m)
        if info.id in out:
            raise ValueError(f"duplicate model id: {info.id}")
        out[info.id] = info
    return out


def all_models() -> list[ModelInfo]:
    return list(load_models().values())


def _alias_index() -> dict[str, str]:
    idx: dict[str, str] = {}
    for info in load_models().values():
        idx[info.id] = info.id
        for a in info.aliases:
            if a in idx and idx[a] != info.id:
                raise ValueError(
                    f"alias collision: {a!r} maps to both {idx[a]!r} and {info.id!r}"
                )
            idx[a] = info.id
    return idx


def resolve_alias(name: str) -> str:
    idx = _alias_index()
    if name not in idx:
        raise KeyError(name)
    return idx[name]


def pricing_for(model_id: str) -> Pricing | None:
    info = load_models().get(model_id)
    return info.pricing if info else None


def capabilities(model_id: str) -> Capabilities:
    return load_models()[model_id].capabilities
