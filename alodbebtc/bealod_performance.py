"""Offline ranking of independently reconciled paper outcomes."""
from dataclasses import dataclass
from decimal import Decimal as D

@dataclass(frozen=True)
class Outcome:
    trade_id: str
    closed_at: int
    net_return: D

def summarize(outcomes, cutoff):
    rows = sorted((r for r in outcomes if r.closed_at < cutoff),
                  key=lambda r: (r.closed_at, r.trade_id))
    if len({r.trade_id for r in rows}) != len(rows):
        raise ValueError("Duplicate outcomes")
    equity = peak = D(1)
    drawdown = D(0)
    for row in rows:
        if not row.net_return.is_finite() or row.net_return <= -1:
            raise ValueError("Invalid net return")
        equity *= 1 + row.net_return
        peak = max(peak, equity)
        drawdown = max(drawdown, 1 - equity / peak)
    n = len(rows)
    return {"samples": n, "net_return": equity - 1,
            "win_rate": D(sum(r.net_return > 0 for r in rows)) / n if n else D(0),
            "max_drawdown": drawdown,
            "research_qualified": n >= 30 and equity > 1 and drawdown <= D("0.15")}

def rank_strategies(histories, cutoff):
    summaries = {name: summarize(rows, cutoff) for name, rows in histories.items()}
    ranked = sorted((name for name, s in summaries.items() if s["research_qualified"]),
                    key=lambda name: (-(summaries[name]["net_return"] -
                                       summaries[name]["max_drawdown"]), name))
    return {"mode": "SHADOW_ONLY", "ranked": ranked, "summaries": summaries}
