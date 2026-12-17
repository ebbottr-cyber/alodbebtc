"""Research-only event gates; never authorize execution."""
from decimal import Decimal as D

def event_candidates(*, migration_verified=False, migration_age_seconds=None,
                     activity=None, price_verified=False, sell_verified=False,
                     holder_verified=False, liquidity_verified=False):
    results = {"migration_hunter": False, "whale_tracker": False}
    if not all(x is True for x in (price_verified, sell_verified,
                                   holder_verified, liquidity_verified)):
        return results
    if (migration_verified is True and type(migration_age_seconds) is int
            and 0 <= migration_age_seconds <= 900):
        results["migration_hunter"] = True
    if not isinstance(activity, dict):
        return results
    samples = activity.get("samples")
    buys = activity.get("large_buys")
    sells = activity.get("large_sells")
    if not all(type(x) is int and x >= 0 for x in (samples, buys, sells)):
        return results
    if buys + sells > samples or samples < 10 or buys < 3 or buys <= 2 * sells:
        return results
    rows = activity.get("largest_trades")
    if not isinstance(rows, list):
        return results
    wallets = {r["wallet"] for r in rows if isinstance(r, dict)
               and r.get("side") == "buy" and isinstance(r.get("wallet"), str)
               and r["wallet"]}
    results["whale_tracker"] = len(wallets) >= 3
    return results
