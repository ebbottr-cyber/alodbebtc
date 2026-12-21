"""Build research features from one Binance Data Vision BTCUSDT Futures kline archive."""

import argparse
import csv
import io
from collections import deque
from pathlib import Path
from statistics import fmean, pstdev
from zipfile import ZipFile


def features(candles):
    window = deque(maxlen=21)
    previous = None
    for candle in candles:
        timestamp = int(candle["close_time"]) // 1000 + 1
        close, volume = float(candle["close"]), float(candle["volume"])
        if close <= 0 or volume <= 0:
            raise ValueError("Nonpositive market data")
        if window and timestamp - window[-1][0] != 900:
            raise ValueError("Discontinuous 15 minute candles")
        if previous:
            observed, last, momentum, volatility, trend, volume_change = previous
            yield ("freqai", "BTC/USDT:USDT", observed, observed, timestamp,
                   close / last - 1, momentum, volatility, trend, volume_change)
        window.append((timestamp, close, volume))
        if len(window) == window.maxlen:
            prices = [row[1] for row in window]
            volumes = [row[2] for row in window]
            returns = [right / left - 1 for left, right in zip(prices, prices[1:])]
            previous = (timestamp, close, close / prices[-5] - 1, pstdev(returns),
                        close / fmean(prices) - 1, volume / fmean(volumes) - 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--round-trip-cost", type=float, required=True)
    args = parser.parse_args()
    if not 0 < args.round_trip_cost < 1:
        parser.error("Specify a positive round-trip cost as a fraction.")
    with ZipFile(args.archive) as archive:
        names = archive.namelist()
        if len(names) != 1 or not names[0].startswith("BTCUSDT-15m-") or not names[0].endswith(".csv"):
            parser.error("Expected one BTCUSDT 15m Futures data CSV.")
        if archive.getinfo(names[0]).file_size > 2_000_000:
            parser.error("Use one monthly dataset.")
        with (io.TextIOWrapper(archive.open(names[0]), encoding="utf-8", newline="") as source,
              args.output.open("x", encoding="utf-8", newline="") as destination):
            writer = csv.writer(destination)
            writer.writerow(("market", "asset", "observed_at", "feature_at", "label_at", "gross_return",
                             "momentum", "volatility", "trend", "volume_change", "cost"))
            for row in features(csv.DictReader(source)):
                writer.writerow((*row, args.round_trip_cost))


if __name__ == "__main__":
    main()
