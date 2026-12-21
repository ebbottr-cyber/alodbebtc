"""Read existing daily Qlib equity data without filling missing sessions or instruments."""

import argparse
import csv
from pathlib import Path

from .v7 import load_json
from .v7_research import FEATURES

REGIONS = {"bist": "tr", "nasdaq": "us"}


def export(args):
    import pandas as pd
    import qlib
    from qlib.constant import REG_US
    from qlib.data import D

    mapping = load_json(args.instruments)
    assets = mapping["assets"]
    benchmark = mapping["benchmark"]
    if mapping.get("market") != args.market or len(assets) > 24 or not assets:
        raise ValueError("Instrument list must match the requested market and contain at most 24 symbols")
    # Qlib's US region settings affect its execution simulator. This integration only reads
    # D.features with the supplied provider's own calendars, including for a BIST provider.
    qlib.init(provider_uri=str(args.provider.resolve(strict=True)), region=REG_US,
              expression_cache=None, dataset_cache=None)
    instrument_list = sorted({*assets.keys(), *assets.values(), benchmark})
    queries = ("$close", "$volume")
    source = D.features(instrument_list, queries, start_time=args.start, end_time=args.end, freq="day")
    dates = pd.DatetimeIndex(D.calendar(start_time=args.start, end_time=args.end, freq="day"))
    if len(dates) < 40 or len(dates) > 780:
        raise ValueError("Select 40 to 780 sessions")
    closes = source["$close"].unstack("instrument").reindex(dates)
    volumes = source["$volume"].unstack("instrument").reindex(dates)
    with args.output.open("x", encoding="utf-8", newline="") as stream:
        output = csv.writer(stream)
        output.writerow(("market", "asset", "observed_at", "feature_at", "label_at",
                         "gross_return", "cost", *FEATURES[args.market]))
        for asset, sector in assets.items():
            close = closes[asset].where(closes[asset] > 0)
            volume = volumes[asset].where(volumes[asset] > 0)
            values = pd.DataFrame({
                "gross_return": close.shift(-1) / close - 1,
                "momentum": close.pct_change(5, fill_method=None),
                "volatility": close.pct_change(fill_method=None).rolling(20).std(),
                "volume_change": volume / volume.rolling(20).mean() - 1,
                "market_trend": closes[benchmark].pct_change(10, fill_method=None),
                "sector_trend": closes[sector].pct_change(10, fill_method=None),
                "label_time": pd.Series(dates, index=dates).shift(-1),
            }).dropna()
            for day, row in values.iterrows():
                # Delay availability until the end of the UTC day for these two exchanges.
                observed = int((day.tz_localize("UTC") + pd.Timedelta(days=1)).timestamp())
                outcome = int((row["label_time"].tz_localize("UTC") + pd.Timedelta(days=1)).timestamp())
                output.writerow((args.market, asset, observed, observed, outcome, row["gross_return"],
                                 args.round_trip_cost, *(row[name] for name in FEATURES[args.market])))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("market", choices=REGIONS)
    parser.add_argument("provider", type=Path)
    parser.add_argument("instruments", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True)
    parser.add_argument("--round-trip-cost", type=float, required=True)
    args = parser.parse_args()
    from datetime import date

    if (not 0 < args.round_trip_cost < 1
            or not 0 < (date.fromisoformat(args.end) - date.fromisoformat(args.start)).days <= 1200):
        parser.error("Specify a positive cost and a date range of at most 1200 days.")
    export(args)


if __name__ == "__main__":
    main()
