"""Score point-in-time market features using an existing HOLD research artifact."""

import argparse
from pathlib import Path
from time import time

from .v7 import MARKETS, age, array, is_number, load_json, paper_only
from .v7_research import FEATURES, atomic_json

NATIVE_MODELS = {
    "LightGBMRegressor": "LightGBMRegressor.model",
    "LightGBMClassifier": "LightGBMClassifier.model",
    "XGBoost": "XGBoost.ubj",
}


def predict(model_path, model_name, values):
    if model_name == "XGBoost":
        from xgboost import Booster, DMatrix

        model = Booster({"nthread": 1})
        model.load_model(model_path)
        return model.predict(DMatrix(values, nthread=1))
    from lightgbm import Booster

    return Booster(model_file=str(model_path)).predict(values, num_threads=1)


def score(directory, model, data, as_of):
    import numpy as np

    report = load_json(directory / "report.json")
    paper_only(report)
    paper_only(data)
    market = report.get("market")
    if (market not in MARKETS or data.get("market") != market or report.get("promotion") != "HOLD"
            or report.get("status") != "SHADOW_REVIEW" or as_of <= report.get("holdout_end", as_of)
            or model not in NATIVE_MODELS
            or model not in {row["model"] for row in report["candidates"]}):
        raise ValueError("Shadow model, market or evaluation horizon does not match")
    horizon = 900 if market in {"freqai", "kaiser"} else 86_400
    feature_rows = []
    signals = []
    for row in array(data, "observations"):
        observed, available, cost = row["observed_at"], row["feature_at"], row["cost"]
        asset = row["asset"]
        features = tuple(row["features"].get(key) for key in FEATURES[market])
        if not isinstance(asset, str) or not asset or len(asset) > 160:
            raise ValueError("Invalid shadow asset")
        if not is_number(observed) or not is_number(available):
            raise ValueError("Invalid shadow observation timestamps")
        entry = {"asset": asset, "observed_at": observed, "expires_at": observed + horizon}
        signals.append(entry)
        if (age(as_of, observed) is None or not 0 < available <= observed <= as_of < observed + horizon
                or not is_number(cost) or not 0 < cost < 1 or not all(map(is_number, features))):
            entry["signal"] = "INVALID"
            continue
        feature_rows.append((entry, cost, features))
    if feature_rows:
        values = np.asarray([features for _, _, features in feature_rows])
        forecasts = predict(directory / NATIVE_MODELS[model], model, values)
        for (entry, cost, _), value in zip(feature_rows, forecasts, strict=True):
            estimate = float(value)
            if not is_number(estimate):
                entry["signal"] = "INVALID"
                continue
            if market == "freqai":
                side = "LONG" if estimate > cost else "SHORT" if estimate < -cost else "WAIT"
            else:
                side = "LONG" if estimate >= .55 else "WAIT"
            entry.update(signal=side, score=estimate)
    return {"mode": "paper", "live_orders": False, "market": market, "model": model,
            "version": report["version"], "scope": "SHADOW", "observed_at": as_of, "signals": signals}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path)
    parser.add_argument("model", choices=NATIVE_MODELS)
    parser.add_argument("observations", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--replay-at", type=int, help="Historical evaluation timestamp")
    args = parser.parse_args()
    now = int(time())
    if args.replay_at is not None and not 0 < args.replay_at <= now:
        parser.error("Replay time must be in the past.")
    report = score(args.artifact, args.model, load_json(args.observations), args.replay_at or now)
    if args.replay_at is not None:
        report["scope"] = "HISTORICAL_REPLAY"
    atomic_json(args.output, report)


if __name__ == "__main__":
    main()
