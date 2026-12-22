"""Deterministic, timestamp-ordered research metrics. No execution dependencies."""
from math import log, sqrt
from statistics import correlation, fmean, pstdev

from .quant_data import bar


def clean_bars(rows, now, step):
    valid = {}
    conflicting = set()
    for row in rows[-720:]:
        try:
            item = bar(row)
        except (TypeError, ValueError, OverflowError):
            continue
        stamp = item[0]
        if stamp + step > now:
            continue
        if stamp in valid and valid[stamp] != item:
            conflicting.add(stamp)
        valid[stamp] = item
    return [valid[stamp] for stamp in sorted(valid.keys() - conflicting)]


def ema(values, duration):
    if len(values) < duration:
        return [None] * len(values)
    last = fmean(values[:duration])
    result = [None] * (duration - 1) + [last]
    for value in values[duration:]:
        last += (value - last) * 2 / (duration + 1)
        result.append(last)
    return result


def wilder(values, duration):
    average = fmean(values[:duration])
    for value in values[duration:]:
        average += (value - average) / duration
    return average


def indicators(bars):
    if len(bars) < 2:
        return {}
    close = [candle[4] for candle in bars]
    changes = [after - before for before, after in zip(close, close[1:])]
    output = {"last": close[-1], "ema_12": ema(close, 12)[-1], "ema_26": ema(close, 26)[-1]}
    diffs = [fast - slow for fast, slow in zip(ema(close, 12), ema(close, 26)) if slow is not None]
    output.update(macd=diffs[-1] if diffs else None,
                  macd_signal=ema(diffs, 9)[-1] if diffs else None)
    if len(changes) >= 14:
        up = wilder([max(ch, 0) for ch in changes], 14)
        down = wilder([max(-ch, 0) for ch in changes], 14)
        output["rsi_14"] = 100 * up / (up + down) if up + down else 50
        output["atr_14"] = wilder([max(h - l, abs(h - prev[4]), abs(l - prev[4]))
                                  for prev, (_, _, h, l, _, _) in zip(bars, bars[1:])], 14)
    if len(close) >= 21:
        rates = [log(after / before) for before, after in zip(close[-21:], close[-20:])]
        stdev = pstdev(rates)
        volume = sum(row[5] for row in bars[-20:])
        baseline_volatility = pstdev(rates[:-1])
        output.update(momentum_20=close[-1] / close[-21] - 1, volatility_per_bar=stdev,
                      vwap_20=sum((h+l+c) / 3 * v for _, _, h, l, c, v in bars[-20:]) / volume if volume else None,
                      anomaly_z=(rates[-1] - fmean(rates[:-1])) / baseline_volatility
                      if baseline_volatility else None)
    if output["ema_26"] is not None:
        movement = output["ema_12"] - output["ema_26"]
        tolerance = (output.get("atr_14") or 0) * .2
        output["regime"] = "UP" if movement > tolerance else "DOWN" if movement < -tolerance else "RANGE"
    return output


def volume_profile(bars):
    if len(bars) < 2:
        return []
    lower = min(row[4] for row in bars)
    upper = max(row[4] for row in bars)
    if upper == lower:
        return [{"price": lower, "volume": sum(row[5] for row in bars)}]
    size = (upper - lower) / 12
    amounts = [0.] * 12
    for _, _, _, _, close, volume in bars:
        amounts[min(11, int((close - lower) / size))] += volume
    return [{"price": lower + size * (index + .5), "volume": volume} for index, volume in enumerate(amounts)]


def pair_correlation(left, right, step):
    def returns(rows):
        return {end[0]: log(end[4] / start[4]) for start, end in zip(rows, rows[1:]) if end[0] - start[0] == step}

    a, b = returns(left), returns(right)
    stamps = sorted(a.keys() & b.keys())
    if len(stamps) < 20:
        return None, len(stamps)
    x, y = [a[t] for t in stamps], [b[t] for t in stamps]
    return (correlation(x, y) if max(x) != min(x) and max(y) != min(y) else None), len(stamps)


def drawdown(equity):
    peak, lowest = 0, 0
    for value in equity:
        peak = max(peak, value)
        if peak:
            lowest = max(lowest, 1 - value / peak)
    return lowest if equity else None


def simulate(bars, first, last, periods, cost):
    close = [item[4] for item in bars[:last]]
    slow = ema(close, periods[1])
    fast = ema(close, periods[0])
    equity, curve, order, markers = 1., [], False, []
    for idx in range(first, last):
        _, opening, _, _, close_price, _ = bars[idx]
        signal = slow[idx-1] is not None and fast[idx-1] > slow[idx-1]
        if order:
            equity *= opening / close[idx-1]
        if signal != order:
            equity *= 1 - cost
            markers.append({"time": bars[idx][0], "side": "BUY" if signal else "SELL", "price": opening})
        order = signal
        if order:
            equity *= close_price / opening
        curve.append(equity)
    if order:
        equity *= 1 - cost
        curve[-1] = equity
    return {"net_return": equity - 1, "drawdown": drawdown(curve), "changes": len(markers),
            "curve": curve, "markers": markers}


def walk_forward(bars, step, fee, slippage):
    if len(bars) < 120 or any(b[0] - a[0] != step for a, b in zip(bars, bars[1:])):
        return None
    cost = fee + slippage
    if not 0 < cost < .05 or min(fee, slippage) < 0:
        raise ValueError("A positive, bounded research cost is required")
    folds = []
    capital = 1.
    for boundary in range(80, len(bars) - 20, 40):
        start, end = boundary + 1, min(boundary + 41, len(bars))
        candidates = [(8, 21), (12, 26), (16, 32)]
        chosen = max(candidates, key=lambda p: simulate(bars, 32, boundary, p, cost)["net_return"])
        result = simulate(bars, start, end, chosen, cost)
        path = [{"time": bar[0], "value": capital * value} for bar, value in zip(bars[start:end], result["curve"])]
        capital *= 1 + result["net_return"]
        folds.append({"train_end": bars[boundary-1][0], "test_start": bars[start][0], "test_end": bars[end-1][0],
                      "ema": chosen, "net_return": result["net_return"], "drawdown": result["drawdown"],
                      "changes": result["changes"], "equity": path, "markers": result["markers"]})
    return {"scope": "RESEARCH", "fee": fee, "slippage": slippage, "embargo_bars": 1,
            "net_return": capital - 1, "folds": folds,
            "drawdown": drawdown([1.] + [p["value"] for f in folds for p in f["equity"]]),
            "automatic_promotion": False}
