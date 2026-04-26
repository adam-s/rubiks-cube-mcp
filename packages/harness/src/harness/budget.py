"""Cost tracking + enforcement.

Per-million-token rates come from `observe.models` (single source of truth in
`packages/observe/data/models.yaml`). `PRICING` is a lazy view over that data
so existing callers can keep using `PRICING[model]` and `model in PRICING`.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass

from observe.models import load_models


class _PricingView(Mapping[str, tuple[float, float]]):
    def _rates(self) -> dict[str, tuple[float, float]]:
        return {
            mid: (m.pricing.input_per_million_usd, m.pricing.output_per_million_usd)
            for mid, m in load_models().items()
        }

    def __getitem__(self, key: str) -> tuple[float, float]:
        return self._rates()[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._rates())

    def __len__(self) -> int:
        return len(self._rates())

    def __contains__(self, key: object) -> bool:
        return key in self._rates()


PRICING: Mapping[str, tuple[float, float]] = _PricingView()


class BudgetExceeded(RuntimeError):
    """Raised when a charge would push spent past the cap."""


@dataclass
class Budget:
    cap_usd: float
    spent_usd: float = 0.0

    def estimate(self, in_tokens: int, out_tokens: int, in_rate: float, out_rate: float) -> float:
        """Cost in USD given per-million-token rates."""
        return (in_tokens * in_rate + out_tokens * out_rate) / 1_000_000.0

    def charge(self, in_tokens: int, out_tokens: int, in_rate: float, out_rate: float) -> None:
        """Record spend and raise BudgetExceeded if the new total is over cap.

        The spend is always recorded (the tokens were already consumed by the
        provider). The exception is for control flow only.
        """
        cost = self.estimate(in_tokens, out_tokens, in_rate, out_rate)
        self.spent_usd += cost
        if self.spent_usd > self.cap_usd:
            raise BudgetExceeded(
                f"charge of ${cost:.6f} pushed spend past cap "
                f"(spent=${self.spent_usd:.6f}, cap=${self.cap_usd:.6f})"
            )

    def remaining(self) -> float:
        return max(0.0, self.cap_usd - self.spent_usd)
