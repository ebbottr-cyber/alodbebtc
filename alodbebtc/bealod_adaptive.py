"""Experimental research only; no execution integration."""
from dataclasses import replace
from decimal import Decimal as D
from .bealod_strategy import evaluate

def candidates(quote, context, limits, now):
    baseline = evaluate(quote, context, limits, now)
    results = {"momentum": baseline}
    age = baseline.pool_age_minutes
    if age is None or age < 15 or baseline.volume_multiple is None:
        return results
    if any(v is None for v in (quote.liquidity, quote.volume, quote.change,
                               quote.buy_ratio, context.hourly_change, context.trades)):
        return results
    if not (quote.liquidity >= D(limits["minimum_liquidity"])
            and quote.volume >= D(limits["minimum_volume_5m"])
            and D(0) < quote.change <= D(limits["maximum_change_5m"])
            and quote.buy_ratio >= max(D("0.60"), D(limits["minimum_buy_ratio"]))
            and context.trades >= 20):
        return results
    rules = {
        "early_growth": age < 360 and context.hourly_change >= 0 and baseline.volume_multiple >= D("1.25"),
        "recovery": age >= 60 and D("-15") <= context.hourly_change < 0 and baseline.volume_multiple >= D("2"),
        "volume_breakout_proxy": age >= 60 and context.hourly_change >= 0
            and quote.change >= D(limits["minimum_change_5m"]) and baseline.volume_multiple >= D("2.5"),
    }
    for name, passed in rules.items():
        results[name] = replace(baseline, eligible=passed,
                                reason="V3 research: " + name if passed else "V3 research: conditions not met")
    return results

def evaluate_adaptive(quote, context, limits, now):
    results = candidates(quote, context, limits, now)
    # Fixed priority until out-of-sample evidence supports learned weights.
    for name in ("momentum", "volume_breakout_proxy", "early_growth", "recovery"):
        decision = results.get(name)
        if decision is not None and decision.eligible:
            return decision
    return results["momentum"]
