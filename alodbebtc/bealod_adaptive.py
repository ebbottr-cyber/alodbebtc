"""Experimental entry research; not wired into execution."""
from dataclasses import replace
from decimal import Decimal as D
from .bealod_strategy import evaluate

def evaluate_adaptive(quote, context, limits, now):
    baseline = evaluate(quote, context, limits, now)
    if baseline.eligible:
        return baseline
    age = baseline.pool_age_minutes
    if age is None or age < 15 or baseline.volume_multiple is None:
        return baseline
    if any(v is None for v in (quote.liquidity, quote.volume, quote.change,
                               quote.buy_ratio, context.hourly_change, context.trades)):
        return baseline
    if not (quote.liquidity >= D(limits["minimum_liquidity"])
            and quote.volume >= D(limits["minimum_volume_5m"])
            and D(0) < quote.change <= D(limits["maximum_change_5m"])
            and quote.buy_ratio >= max(D("0.60"), D(limits["minimum_buy_ratio"]))
            and context.trades >= 20):
        return baseline
    if age < 360 and context.hourly_change >= 0 and baseline.volume_multiple >= D("1.25"):
        return replace(baseline, eligible=True, reason="V3 research: early growth")
    if age >= 60 and D("-15") <= context.hourly_change < 0 and baseline.volume_multiple >= D("2"):
        return replace(baseline, eligible=True, reason="V3 research: recovery")
    return baseline
