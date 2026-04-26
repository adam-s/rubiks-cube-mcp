import pytest
from harness.budget import PRICING, Budget, BudgetExceeded


def test_estimate_uses_per_million_rates():
    b = Budget(cap_usd=1.0)
    # 1M input @ $1, 1M output @ $5 -> $6
    assert b.estimate(1_000_000, 1_000_000, 1.0, 5.0) == pytest.approx(6.0)


def test_charge_accumulates():
    b = Budget(cap_usd=1.0)
    b.charge(100_000, 100_000, 1.0, 5.0)  # $0.10 + $0.50 = $0.60
    assert b.spent_usd == pytest.approx(0.6)
    b.charge(10_000, 10_000, 1.0, 5.0)  # $0.06
    assert b.spent_usd == pytest.approx(0.66)


def test_charge_raises_when_over_cap():
    b = Budget(cap_usd=0.05)
    with pytest.raises(BudgetExceeded):
        b.charge(1_000_000, 1_000_000, 1.0, 5.0)
    # The spend IS recorded (tokens were already consumed by the provider).
    # The exception is control flow; the spend stays accounted-for.
    assert b.spent_usd > b.cap_usd


def test_pricing_keys_present():
    assert {"claude-haiku-4-5", "claude-opus-4-7", "gpt-4o-mini", "gpt-5"} <= set(PRICING)
    for k, (i, o) in PRICING.items():
        if k == "fake":
            assert i == 0.0 and o == 0.0
        else:
            assert i > 0 and o > 0, k
