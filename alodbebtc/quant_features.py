"""Export point-in-time Binance Futures samples for existing Academy research jobs."""
import argparse
import csv
from contextlib import closing
from pathlib import Path
from statistics import fmean
from time import monotonic, time

from .quant_analytics import indicators
from .quant_data import SYMBOL, connect, ram_allowed

STEP = 900
WARMUP = 35
FIELDS = ("market","asset","observed_at","feature_at","label_at","gross_return","cost",
          "momentum","volatility","trend","volume_change")


def candles_from_archive(path, symbol, now):
    with closing(connect(path)) as db:
        deadline = monotonic() + 4
        db.set_progress_handler(lambda: int(monotonic() > deadline),1000)
        source = db.execute("""SELECT stamp,opening,high,low,close,volume FROM bars
                               WHERE symbol=? ORDER BY stamp DESC LIMIT 30000""",(symbol,)).fetchall()
    groups = {}
    for row in reversed(source):
        start = row[0] // STEP * STEP
        if start + STEP <= now:
            groups.setdefault(start,[]).append(row)
    return [(stamp, chunk[0][1], max(r[2] for r in chunk), min(r[3] for r in chunk),
             chunk[-1][4],sum(r[5] for r in chunk))
            for stamp,chunk in groups.items()
            if [r[0] for r in chunk] == list(range(stamp,stamp+STEP,60))]


def examples(candles, symbol, horizon, cost):
    for index in range(WARMUP-1,len(candles)-horizon):
        history = candles[index-WARMUP+1:index+1]
        future = candles[index+1:index+horizon+1]
        window = history + future
        if any(after[0] - before[0] != STEP for before,after in zip(window,window[1:])):
            continue
        stats = indicators(history)
        before = fmean(item[5] for item in history[-21:-1])
        if not before:
            continue
        final = history[-1][0] + STEP
        yield ("freqai",symbol,final,final,future[-1][0]+STEP,future[-1][4]/future[0][1]-1,cost,
               stats["momentum_20"],stats["volatility_per_bar"],
               stats["ema_12"]/stats["ema_26"]-1,history[-1][5]/before-1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("symbol")
    parser.add_argument("--horizon",default=4,type=int)
    parser.add_argument("--round-trip-cost",default=.0016,type=float)
    parser.add_argument("--academy-lock",type=Path)
    args = parser.parse_args()
    if not SYMBOL.fullmatch(args.symbol) or not 1 <= args.horizon <= 32 or not 0 < args.round_trip_cost < .1:
        parser.error("Invalid research symbol, horizon or cost")
    if not ram_allowed() or (args.academy_lock and args.academy_lock.exists()):
        parser.exit(2,"HOLD: RAM or Academy lock\n")
    candles = candles_from_archive(args.database,args.symbol,time())
    rows = list(examples(candles,args.symbol,args.horizon,args.round_trip_cost))
    if len(rows) < 250:
        parser.exit(3,"Fewer than 250 mature, gap-free samples\n")
    with args.output.open("x",encoding="utf-8",newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(FIELDS)
        writer.writerows(rows)
    print(f"Exported {len(rows)} mature research samples")


if __name__ == "__main__":
    main()
