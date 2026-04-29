"""CLI entry: `python -m harness`."""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path
from typing import Any

import observe
from observe.models import resolve_alias

from harness.budget import PRICING, Budget
from harness.providers.fake import (
    scenario_flail_then_quit,
    scenario_perfect_solve,
    scenario_use_hint,
)
from harness.runner import DEFAULT_PROMPT, RunConfig, Runner
from harness.tools import MCPSession

SCENARIOS = {
    "perfect": scenario_perfect_solve,
    "hint": scenario_use_hint,
    "flail": scenario_flail_then_quit,
}

_PROVIDER_DEFAULTS = {"fake": "fake", "openai": "gpt-4o-mini", "claude": "claude-haiku-4-5"}


def _resolve_model(provider: str, model: str | None) -> str:
    return resolve_alias(model or _PROVIDER_DEFAULTS[provider])


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m harness")
    p.add_argument("--provider", choices=["fake", "openai", "claude"], default="fake")
    p.add_argument("--model", default=None)
    p.add_argument("--scenario", choices=list(SCENARIOS), default="perfect")
    p.add_argument("--runs", type=int, default=1)
    p.add_argument("--turns", type=int, default=20)
    p.add_argument("--budget", type=float, default=0.05, dest="budget_usd")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--max-tokens", type=int, default=512)
    p.add_argument("--prompt", type=Path, default=None, help="Path to a prompt file.")
    p.add_argument("--workspace", default="default")
    p.add_argument(
        "--wall-seconds",
        type=float,
        default=120.0,
        help="Wallclock cap for the claude subprocess. Hard kill if exceeded.",
    )
    return p


def _preflight(
    *,
    provider: str,
    model: str,
    prompt: str,
    runs: int,
    turns: int,
    max_tokens: int,
    budget_usd: float,
) -> bool:
    """Print a worst-case estimate; require interactive y/yes to continue.

    For unknown models we still gate on confirmation (no estimate), so a
    typo or new model name can't silently bypass cost controls.
    """
    if model not in PRICING:
        print(f"Provider: {provider}\nModel:    {model} (NOT in PRICING — no estimate available)")
        print(f"Runs: {runs}  Max turns/run: {turns}  Budget cap: ${budget_usd:.4f}")
        if provider == "claude":
            print(
                "Note: Claude Code drives its own loop; budget cap is NOT enforced — wallclock timeout only."
            )
        print("Continue without estimate? [y/N]: ", end="", flush=True)
        try:
            line = sys.stdin.readline()
        except KeyboardInterrupt:
            line = ""
        return line.strip().lower() in ("y", "yes")
    initial_in = len(prompt) // 4 + 500
    total_in = runs * (initial_in + turns * 200)
    total_out = runs * turns * max_tokens
    in_rate, out_rate = PRICING[model]
    estimate = Budget(cap_usd=budget_usd).estimate(total_in, total_out, in_rate, out_rate)

    print(f"Provider: {provider}\nModel:    {model}\nRuns:     {runs}\nMax turns/run: {turns}")
    print(f"Worst-case estimated spend: ${estimate:.4f}\nBudget cap: ${budget_usd:.4f}")
    if provider == "claude":
        print("Note: Claude Code drives its own loop; budget cap is NOT enforced — estimate only.")
    print("Continue? [y/N]: ", end="", flush=True)
    try:
        line = sys.stdin.readline()
    except KeyboardInterrupt:
        line = ""
    return line.strip().lower() in ("y", "yes")


def _prompt_name(prompt_path: Path | None) -> str:
    return prompt_path.stem if prompt_path is not None else "default"


def _make_provider(args, model: str):
    """Construct a fresh provider for one run."""
    if args.provider == "openai":
        from harness.providers.openai import OpenAIProvider

        return OpenAIProvider(model=model, max_tokens=args.max_tokens)
    factory = SCENARIOS[args.scenario]
    if args.scenario == "flail":
        return factory(turns=5, seed=args.seed)
    return factory(scramble_seed=args.seed)


async def _run_mcp(args, prompt: str, model: str, budget: Budget) -> list:
    """Run the OpenAI/fake paths through one shared MCPSession + observe session."""
    runner = Runner(budget=budget)
    session_meta: dict[str, Any] = {
        "model": model,
        "provider": args.provider,
        "prompt_name": _prompt_name(args.prompt),
    }
    sid = observe.start_session(workspace=args.workspace, meta=session_meta)
    pricing_key = model if args.provider == "openai" and model in PRICING else None

    results = []
    async with MCPSession() as session:
        for _ in range(args.runs):
            cfg = RunConfig(
                provider=_make_provider(args, model),
                prompt=prompt,
                max_turns=args.turns,
                workspace=args.workspace,
                session_id=sid,
                run_meta={"model": model, "provider": args.provider},
                pricing_key=pricing_key,
            )
            results.append(await runner.run(cfg, session))
    return results


async def _run_claude(args, prompt: str, model: str) -> list:
    from harness.claude_code import run_claude_code

    sid = observe.start_session(
        workspace=args.workspace,
        meta={"model": model, "provider": "claude", "prompt_name": _prompt_name(args.prompt)},
    )
    results = []
    for _ in range(args.runs):
        cfg = RunConfig(
            prompt=prompt,
            max_turns=args.turns,
            workspace=args.workspace,
            session_id=sid,
            run_meta={"model": model, "provider": "claude"},
        )
        results.append(await run_claude_code(cfg, model=model, wall_seconds=args.wall_seconds))
    return results


async def _async_main(args, prompt: str, model: str, budget: Budget) -> list:
    if args.provider == "claude":
        return await _run_claude(args, prompt, model)
    return await _run_mcp(args, prompt, model, budget)


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    prompt = args.prompt.read_text(encoding="utf-8") if args.prompt else DEFAULT_PROMPT
    model = _resolve_model(args.provider, args.model)
    budget = Budget(cap_usd=args.budget_usd)

    if args.provider == "openai":
        if not os.environ.get("OPENAI_API_KEY"):
            print(
                "OPENAI_API_KEY is not set. Source it from your existing env: "
                "'set -a && source ~/Projects/language/.env && set +a'",
                file=sys.stderr,
            )
            return 2

    if args.provider in ("openai", "claude"):
        if not _preflight(
            provider=args.provider,
            model=model,
            prompt=prompt,
            runs=args.runs,
            turns=args.turns,
            max_tokens=args.max_tokens,
            budget_usd=args.budget_usd,
        ):
            print("Aborted.", file=sys.stderr)
            return 1

    results = asyncio.run(_async_main(args, prompt, model, budget))

    for r in results:
        print(
            f"Run {r.run_id or '(none)'}  provider={args.provider:<6s}  model={model:<22s}  "
            f"status={r.status:14s}  turns={r.turns:>2}  "
            f"facelet={r.final_facelet[:8]}...  spent=${r.spent_usd:.4f}"
        )
    print(f"Total spent (in-process): ${budget.spent_usd:.4f} / ${budget.cap_usd:.4f} cap")
    return 0


if __name__ == "__main__":
    sys.exit(main())
