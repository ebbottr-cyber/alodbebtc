"""One-shot research runner for the existing Academy, with no order or promotion path."""

import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
from contextlib import nullcontext
from itertools import islice
from pathlib import Path
from time import sleep, time
from uuid import uuid4

from .v7 import MARKETS, age, load_json, paper_only, read_process
from .v7_memory import windows_job

FEATURES = {
    "freqai": ("momentum", "volatility", "trend", "volume_change"),
    "kaiser": ("momentum", "liquidity", "volume", "buy_pressure", "volatility", "concentration"),
    "bist": ("momentum", "volatility", "volume_change", "market_trend", "sector_trend"),
    "nasdaq": ("momentum", "volatility", "volume_change", "market_trend", "sector_trend"),
}
MAX_ROWS = 40_000
MAX_INPUT_BYTES = 48 * 1024 ** 2
BUDGET = 5 * 1024 ** 3
MIN_FREE_DISK = 1024 ** 3
MAX_KEEP_VERSIONS = 24
CPU_ENV = {"OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "NUMEXPR_MAX_THREADS": "1", "MKL_NUM_THREADS": "1"}


class Hold(ValueError):
    pass


def max_memory():
    import psutil

    return psutil.virtual_memory().percent >= 85


def freqai_idle(heartbeat):
    try:
        entry = load_json(heartbeat, 16_384)
        paper_only(entry)
        if entry.get("market") != "freqai":
            return False
        recent = age(time(), entry["observed_at"])
        if recent is None or recent > 30:
            return False
        running, _ = read_process(entry["process"])
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return ((running is True and entry.get("state") == "RUNNING")
            or (running is False and entry.get("state") == "STOPPED"))


def atomic_json(path, value):
    temp = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        with temp.open("x", encoding="utf-8") as stream:
            json.dump(value, stream, allow_nan=False, indent=2)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def rows_from_csv(dataset, market, minimum_cost):
    import math

    if dataset.stat().st_size > MAX_INPUT_BYTES:
        raise Hold("DATASET_TOO_LARGE")
    now = time()
    rows = []
    identities = set()
    with dataset.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"market", "asset", "observed_at", "feature_at", "label_at", "gross_return", "cost", *FEATURES[market]}
        if not required.issubset(reader.fieldnames or ()):
            raise Hold("MISSING_POINT_IN_TIME_FIELDS")
        for row in reader:
            if len(rows) >= MAX_ROWS:
                raise Hold("DATASET_ROW_LIMIT")
            observed, available, label = (int(row[key]) for key in ("observed_at", "feature_at", "label_at"))
            gross, cost = float(row["gross_return"]), float(row["cost"])
            features = tuple(float(row[key]) for key in FEATURES[market])
            identity = (observed, row["asset"])
            if (row["market"] != market or not row["asset"] or identity in identities
                    or not 0 < available <= observed < label <= now or label - observed > 32 * 86400
                    or not all(math.isfinite(value) for value in (gross, cost, *features))
                    or not minimum_cost <= cost < 1 or not -1 < gross < 10):
                raise Hold("INVALID_OR_DUPLICATE_DATA")
            identities.add(identity)
            rows.append((observed, label, gross, cost, features))
    if len(rows) < 250:
        raise Hold("INSUFFICIENT_ROWS")
    return sorted(rows)


def walk_forward(times, maturity):
    import numpy as np

    unique = np.unique(times)
    if len(unique) < 80:
        raise Hold("INSUFFICIENT_DISTINCT_TIMESTAMPS")
    for start, stop in ((50, 65), (65, 80), (80, 100)):
        cutoff = unique[len(unique) * start // 100]
        end = unique[len(unique) * stop // 100] if stop < 100 else unique[-1] + 1
        train = np.flatnonzero((times < cutoff) & (maturity < cutoff))
        test = np.flatnonzero((times >= cutoff) & (times < end))
        if len(train) < 80 or len(test) < 30:
            raise Hold("INSUFFICIENT_PURGED_FOLD")
        yield train, test


def estimator(name, regression):
    if name.startswith("LightGBM"):
        from lightgbm import LGBMClassifier, LGBMRegressor

        factory = LGBMRegressor if regression else LGBMClassifier
        return factory(n_estimators=75, num_leaves=15, n_jobs=1, verbosity=-1, random_state=42)
    from xgboost import XGBClassifier, XGBRegressor

    factory = XGBRegressor if regression else XGBClassifier
    return factory(n_estimators=75, max_depth=4, tree_method="hist", n_jobs=1, random_state=42)


def score(y, predicted_up, net):
    import numpy as np
    from sklearn.metrics import balanced_accuracy_score

    return {
        "balanced_accuracy": float(balanced_accuracy_score(y, predicted_up)),
        "net_mean": float(np.mean(net)),
        "net_return": float(np.sum(net)),
        "evaluated_trades": int(np.count_nonzero(net)),
    }


def train_batch(name, market, x, gross, costs, folds, output):
    import numpy as np

    regression = market == "freqai"
    target = gross if regression else gross > costs
    scores = []
    for train, test in folds:
        y = gross[test] > costs[test]
        if np.unique(y).size < 2 or np.unique(gross[train] > costs[train]).size < 2:
            raise Hold("CLASS_ABSENT_IN_FOLD")
        model = estimator(name, regression)
        model.fit(x[train], target[train])
        if regression:
            prediction = model.predict(x[test])
            direction = np.where(prediction > costs[test], 1, np.where(prediction < -costs[test], -1, 0))
        else:
            direction = (model.predict_proba(x[test])[:, 1] >= .55).astype(int)
        net = direction * gross[test] - (direction != 0) * costs[test]
        scores.append(score(y, direction > 0, net))
    # The artifact is the model evaluated against the last untouched fold.
    target_path = output / f"{name}.model"
    if name.startswith("LightGBM"):
        model.booster_.save_model(str(target_path))
    else:
        model.save_model(str(target_path.with_suffix(".ubj")))
    return {"model": name, **scores[-1], "walk_forward": scores[:-1]}


def train_online(x, times, maturity, gross, costs, folds):
    from heapq import heappop, heappush

    import numpy as np
    from river import linear_model, preprocessing

    outcomes = gross > costs
    scores = []
    for train, test in folds:
        model = preprocessing.StandardScaler() | linear_model.LogisticRegression()
        for index in train[np.argsort(maturity[train], kind="stable")]:
            model.learn_one(dict(enumerate(x[index])), bool(outcomes[index]))
        waiting = []
        predictions = []
        for index in test:
            while waiting and waiting[0][0] < times[index]:
                _, eligible = heappop(waiting)
                model.learn_one(dict(enumerate(x[eligible])), bool(outcomes[eligible]))
            probability = model.predict_proba_one(dict(enumerate(x[index]))).get(True, 0.)
            predictions.append(probability >= .55)
            heappush(waiting, (maturity[index], index))
        direction = np.asarray(predictions)
        scores.append(score(outcomes[test], direction, direction * (gross[test] - costs[test])))
    # This verifier records incremental evaluation and keeps no serialized online state.
    return {"model": "River", **scores[-1], "walk_forward": scores[:-1]}


def train(dataset, market, output, minimum_cost):
    import numpy as np

    rows = rows_from_csv(dataset, market, minimum_cost)
    times, maturity, gross, costs, features = zip(*rows)
    times, maturity, gross, costs, x = map(np.asarray, (times, maturity, gross, costs, features))
    folds = list(walk_forward(times, maturity))
    candidates = [train_batch("LightGBMRegressor" if market == "freqai" else "LightGBMClassifier",
                              market, x, gross, costs, folds, output)]
    if market in {"freqai", "nasdaq"}:
        candidates.append(train_batch("XGBoost", market, x, gross, costs, folds, output))
    if market == "kaiser":
        candidates.append(train_online(x, times, maturity, gross, costs, folds))
    holdout = folds[-1][1]
    baseline = score(gross[holdout] > costs[holdout], np.ones(len(holdout), dtype=bool),
                     gross[holdout] - costs[holdout])
    return {"status": "SHADOW_REVIEW", "trained_at": int(time()), "rows": len(rows),
            "candidates": candidates, "baseline_always_long": baseline,
            "holdout_start": int(times[holdout[0]]), "holdout_end": int(times[holdout[-1]])}


def worker(args):
    if sys.stdin.readline().strip() != "start":
        return 3
    if os.name != "nt":
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (BUDGET, BUDGET))
    result = {"mode": "paper", "live_orders": False, "market": args.market,
              "version": args.output.name, "promotion": "HOLD"}
    try:
        result.update(train(args.dataset, args.market, args.output, args.minimum_cost))
    except (Hold, ImportError, OSError, ValueError, ArithmeticError) as error:
        result.update(status="HOLD", reason=str(error) if isinstance(error, Hold) else type(error).__name__)
    atomic_json(args.output / "report.json", result)
    return 0


def worker_rss(process):
    import psutil

    return sum(child.memory_info().rss for child in [process, *process.children(recursive=True)]
               if child.is_running())


def execute(args, output):
    import psutil

    if max_memory() or not freqai_idle(args.freqai_heartbeat):
        return "HEAVY_WORK_DEFERRED"
    command = [sys.executable, "-m", "alodbebtc.v7_research", args.market, str(args.dataset),
               str(output), "--worker", "--minimum-cost", str(args.minimum_cost)]
    with subprocess.Popen(command, stdin=subprocess.PIPE, text=True, env={**os.environ, **CPU_ENV}) as child:
        process = psutil.Process(child.pid)
        try:
            job = windows_job(child.pid, BUDGET) if os.name == "nt" else nullcontext()
            with job:
                child.stdin.write("start\n")
                child.stdin.flush()
                while child.poll() is None:
                    try:
                        used = worker_rss(process)
                    except psutil.NoSuchProcess:
                        continue
                    if used >= BUDGET or max_memory() or not freqai_idle(args.freqai_heartbeat):
                        for descendant in process.children(recursive=True):
                            try:
                                descendant.kill()
                            except psutil.NoSuchProcess:
                                pass
                        return "MEMORY_OR_FREQAI_GUARD"
                    sleep(.25)
                if child.returncode != 0:
                    return "RESEARCH_PROCESS_FAILED"
        except OSError:
            return "WORKER_GUARD_UNAVAILABLE"
        finally:
            if child.poll() is None:
                child.kill()
    return None


def schedule(args):
    root = args.output.resolve(strict=True)
    if not root.is_dir() or not (root / ".alodbe-research-root").is_file():
        raise Hold("EXISTING_ACADEMY_RESEARCH_ROOT_REQUIRED")
    lock = root / ".training.lock"
    try:
        lock.mkdir()
    except FileExistsError as error:
        raise Hold("RESEARCH_SLOT_BUSY") from error
    try:
        market = root / args.market
        market.mkdir(exist_ok=True)
        version = uuid4().hex
        retained = islice((item for item in market.iterdir() if item.is_dir()), MAX_KEEP_VERSIONS)
        reason = None
        if sum(1 for _ in retained) >= MAX_KEEP_VERSIONS or shutil.disk_usage(market).free < MIN_FREE_DISK:
            reason = "RESEARCH_DISK_BUDGET"
        elif max_memory() or not freqai_idle(args.freqai_heartbeat):
            reason = "HEAVY_WORK_DEFERRED"
        else:
            output = market / version
            output.mkdir()
            reason = execute(args, output)
        if reason:
            report = {"mode": "paper", "live_orders": False, "market": args.market,
                      "version": version, "promotion": "HOLD", "status": "HOLD", "reason": reason}
        else:
            report = load_json(output / "report.json")
        if report["status"] == "SHADOW_REVIEW" or not (market / "latest.json").exists():
            atomic_json(market / "latest.json", report)
        atomic_json(market / "last-attempt.json", report)
        print(json.dumps(report))
        return 0 if report["status"] == "SHADOW_REVIEW" else 2
    finally:
        lock.rmdir()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("market", choices=MARKETS)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--freqai-heartbeat", type=Path)
    parser.add_argument("--minimum-cost", type=float, required=True)
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not 0 < args.minimum_cost < 1 or os.environ.get("ALODBEBTC_MODE", "paper") != "paper":
        parser.error("Paper mode and a positive transaction cost floor are required")
    if args.worker:
        return worker(args)
    if args.freqai_heartbeat is None:
        parser.error("--freqai-heartbeat is required")
    try:
        return schedule(args)
    except (Hold, OSError, ImportError) as error:
        print(f"HOLD: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
