"""Read-only evidence for the four external paper markets."""

import json
import logging
import math
import re
import sqlite3
from http.client import HTTPConnection, HTTPException
import tomllib
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Lock
from time import monotonic, time
from urllib.parse import urlsplit

MARKETS = ("freqai", "kaiser", "bist", "nasdaq")
SIGNALS = {"LONG", "SHORT", "WAIT", "INVALID"}
ACTIVE = {"RUNNING", "TRAINING", "DOWNLOADING"}
STATES = ACTIVE | {"STOPPED", "ERROR", "WAITING", "RAM HOLD"}
HEARTBEAT_MAX_AGE = 90
LIMITS = dict(zip(MARKETS, (20, 30, 10, 10)))
METRICS = (
    "equity", "cash", "realized", "unrealized", "daily_pnl", "weekly_pnl", "monthly_pnl",
    "open_positions", "trade_count", "win_rate", "scanned_assets", "starting_capital",
    "available_capital", "used_capital", "total_pnl", "total_return", "daily_return", "exposure",
    "commission", "slippage", "profit_factor", "sharpe", "max_drawdown", "average_gain", "average_loss",
    "buy_signals", "sell_signals", "daily_loss_limit", "win_count", "closed_trade_count",
)
MAX_JSON = 1_048_576
MAX_ROWS = 200
PAIR = re.compile(r"[A-Z0-9]{1,24}/USDT:USDT")
MODEL = re.compile(r"[a-zA-Z0-9_-]{1,100}")
LOG_HEARTBEAT = re.compile(r"Bot heartbeat\. PID=(\d+), .*state='([A-Z_]+)'$")
LOG_START = re.compile(r"Starting training (\S+) ")
LOG_DONE = re.compile(r"Done training (\S+) ")


class ModeError(ValueError):
    pass


def load_json(path, limit=MAX_JSON):
    with Path(path).open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("JSON source exceeds its size limit")
    return decode_source(data)


def decode_source(data):
    if len(data) > MAX_JSON:
        raise ValueError("Snapshot exceeds its size limit")
    value = json.loads(data)
    if not isinstance(value, dict):
        raise ValueError("JSON source must be an object")
    return value


def local_snapshot(url):
    parsed = urlsplit(url)
    if (parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "::1"}
            or parsed.username is not None or parsed.fragment or not parsed.path.startswith("/")
            or parsed.path.startswith("//")):
        raise ValueError("Snapshot API must be local HTTP")
    connection = HTTPConnection(parsed.hostname, parsed.port or 80, timeout=.5)
    try:
        connection.request("GET", parsed.path + ("?" + parsed.query if parsed.query else ""),
                           headers={"Accept": "application/json", "Connection": "close"})
        with connection.getresponse() as response:
            if response.status != 200:
                raise OSError("Snapshot endpoint unavailable")
            return decode_source(response.read(MAX_JSON + 1))
    finally:
        connection.close()


def paper_only(value):
    if value.get("mode") != "paper" or value.get("live_orders") is not False:
        raise ModeError("Paper mode has not been established")


def is_number(value):
    return type(value) in (int, float) and -1e100 < value < 1e100 and math.isfinite(value)


def age(now, stamp):
    if not is_number(stamp) or stamp <= 0 or stamp > now + 5:
        return None
    return max(0, now - stamp)


def text(value, size=160):
    return value[:size] if isinstance(value, str) else None


def array(source, key, limit=MAX_ROWS):
    rows = source.get(key, [])
    if not isinstance(rows, list) or len(rows) > limit:
        raise ValueError(f"{key} exceeds its row limit or is invalid")
    return rows


def read_process(value):
    """Check PID identity and RSS using the operator's existing psutil installation."""
    import psutil

    if not isinstance(value, dict):
        raise ValueError("Process identity is missing")
    pid, started = value.get("pid"), value.get("created_at")
    image = value.get("executable")
    if type(pid) is not int or pid <= 0 or not is_number(started):
        raise ValueError("Invalid process identity")
    try:
        process = psutil.Process(pid)
        if abs(process.create_time() - started) > 1 or process.status() == psutil.STATUS_ZOMBIE:
            return False, None
        if image and Path(process.exe()).resolve() != Path(image).resolve():
            return False, None
        return True, process.memory_info().rss
    except psutil.NoSuchProcess:
        return False, None
    except psutil.AccessDenied:
        return None, None


def native_freqai_heartbeat(source):
    """Read recent official Freqtrade log lines when a structured heartbeat is unavailable."""
    import psutil

    config_path = Path(source["freqai_config"]).resolve(strict=True)
    config = load_json(config_path)
    if config.get("dry_run") is not True or config.get("add_config_files"):
        raise ModeError("Freqtrade dry_run is not verified")
    offset = source["log_utc_offset_minutes"]
    if type(offset) is not int or not -840 <= offset <= 840:
        raise ValueError("Freqtrade log UTC offset required")
    zone = timezone(timedelta(minutes=offset))
    with Path(source["log"]).open("rb") as stream:
        size = stream.seek(0, 2)
        stream.seek(max(0, size - 131_072))
        lines = stream.read(131_072).decode("utf-8", errors="replace").splitlines()
    beat = None
    training = None
    for line in lines:
        head, separator, message = line.partition(" - freqtrade.")
        if not separator:
            continue
        try:
            observed = datetime.fromisoformat(head.replace(",", ".")).replace(tzinfo=zone).timestamp()
        except ValueError:
            continue
        match = LOG_HEARTBEAT.search(message)
        if match:
            beat = (observed, int(match[1]), match[2])
        if "freqai" in message:
            started = LOG_START.search(message)
            done = LOG_DONE.search(message)
            if started:
                training = (started[1], observed)
            elif done and training and done[1] == training[0]:
                training = None
    if beat is None:
        raise ValueError("No native Freqtrade heartbeat found")
    observed, pid, state = beat
    try:
        process = psutil.Process(pid)
        created = process.create_time()
        arguments = process.cmdline()
    except psutil.NoSuchProcess:
        return {"mode": "paper", "live_orders": False, "market": "freqai", "state": "STOPPED",
                "observed_at": observed, "process": {"pid": pid, "created_at": observed}}
    except psutil.AccessDenied as error:
        raise OSError("Freqtrade process is inaccessible") from error
    configured = [arguments[index + 1] for index, arg in enumerate(arguments[:-1]) if arg in {"-c", "--config"}]
    configured.extend(arg.split("=", 1)[1] for arg in arguments if arg.startswith("--config="))
    if (created > observed or "trade" not in arguments or len(configured) != 1
            or Path(configured[0]).resolve() != config_path
            or not any("freqtrade" in arg.lower() for arg in arguments)):
        raise ValueError("Native log could not be matched to the configured process")
    if state == "RUNNING" and training is not None and training[1] >= created:
        state = "TRAINING"
    return {"mode": "paper", "live_orders": False, "market": "freqai", "state": state,
            "observed_at": observed, "active_pair": training[0] if state == "TRAINING" else None,
            "process": {"pid": pid, "created_at": created}}


def freqai_models(config, model_dir, now):
    pairlist = config["exchange"]["pair_whitelist"]
    if (not isinstance(pairlist, list) or not 0 < len(pairlist) <= 500
            or any(not isinstance(pair, str) or not PAIR.fullmatch(pair) for pair in pairlist)
            or len(set(pairlist)) != 100):
        raise ValueError("Expected distinct Binance USDT Futures pairs")
    dictionary = load_json(Path(model_dir) / "pair_dictionary.json")
    trained = {}
    for pair in pairlist:
        metadata = dictionary.get(pair, {})
        stamp, model = metadata.get("trained_timestamp"), metadata.get("model_filename")
        if type(stamp) is not int or age(now, stamp) is None or not isinstance(model, str) or not MODEL.fullmatch(model):
            continue
        root = Path(model_dir) / f"sub-train-{pair.split('/')[0]}_{stamp}"
        artifact = root / f"{model}_model.joblib"
        try:
            if artifact.stat().st_size > 0 and (root / f"{model}_metadata.json").stat().st_size > 0:
                trained[pair] = stamp
        except FileNotFoundError:
            continue
    return trained, pairlist


def freqai_progress(source, heartbeat, now):
    config = load_json(source["freqai_config"])
    if config.get("dry_run") is not True or config.get("add_config_files"):
        raise ModeError("Resolved Freqtrade configuration must confirm dry_run")
    settings = config["freqai"]
    checks = {
        "starting_capital": config.get("dry_run_wallet") == 10000,
        "max_positions": config.get("max_open_trades") == 20,
        "stake_amount": config.get("stake_amount") == 100,
        "market": (config.get("exchange", {}).get("name") == "binance"
                   and config.get("trading_mode") == "futures" and config.get("stake_currency") == "USDT"),
        "timeframe": config.get("timeframe") == "15m",
        "training_days": settings.get("train_period_days") == 90,
        "retrain_hours": settings.get("live_retrain_hours") == 24,
        "model": config.get("freqaimodel") == "LightGBMRegressor",
    }
    trained, universe = freqai_models(config, source["model_dir"], now)
    active_pair = heartbeat.get("active_pair")
    cycle = heartbeat.get("training_cycle_started")
    completed = (sum(stamp >= cycle for stamp in trained.values()) if age(now, cycle) is not None else None)
    return {
        "checks": checks, "trained_pairs": len(trained),
        "configured_pairs": len(universe), "coverage_pct": len(trained) * 100 / len(universe),
        "cycle_completed_pairs": completed,
        "cycle_pct": None if completed is None else completed * 100 / len(universe),
        "active_pair": active_pair if active_pair in universe else None,
        "last_model_at": max(trained.values(), default=None),
        "pairs": [{"asset": pair, "trained_at": trained.get(pair),
                   "age_seconds": age(now, trained.get(pair))} for pair in universe],
    }


def freqai_trades(path):
    """Use the Freqtrade trades ledger for outcomes, leaving cash and live marks to wallet snapshots."""
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=.15)) as db:
        db.row_factory = sqlite3.Row
        deadline = monotonic() + .25
        db.set_progress_handler(lambda: int(monotonic() > deadline), 1000)
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        opened = db.execute("""
            SELECT id, pair, is_short, open_rate, stake_amount, open_date
            FROM trades WHERE is_open=1 ORDER BY id DESC LIMIT 101
        """).fetchall()
        closed = db.execute("""
            SELECT id, pair, is_short, close_rate, close_profit_abs, close_date
            FROM trades WHERE is_open=0 ORDER BY id DESC LIMIT 101
        """).fetchall()
    if len(opened) > 100:
        raise ValueError("Open position ledger exceeds the expected size")
    positions = [{"asset": row["pair"], "side": "SHORT" if row["is_short"] else "LONG",
                  "entry": row["open_rate"], "stake": row["stake_amount"], "timestamp": row["open_date"]}
                 for row in opened]
    trades = [{"id": row["id"], "asset": row["pair"], "pnl": row["close_profit_abs"],
               "timestamp": row["close_date"]} for row in closed[:100]]
    return positions, trades


def sanitize_row(row, fields):
    if not isinstance(row, dict):
        raise ValueError("Invalid snapshot row")
    return {key: value if is_number(value) else text(value) for key in fields
            if (value := row.get(key)) is not None}


def snapshot_data(source, now):
    paper_only(source)
    rating = source.get("ai") or {}
    if not isinstance(rating, dict):
        raise ValueError("Invalid model metadata")
    fields = ("connection", "active_model", "active_version", "shadow_model", "shadow_version",
              "training_state", "training_pct", "training_rows", "last_train_at", "next_train_at", "ram_bytes",
              "validation_metric", "validation_value", "academy_status", "model_type", "validation_status")
    account = source.get("account") or {}
    if not isinstance(account, dict):
        raise ValueError("Invalid portfolio data")
    graph = [sanitize_row(row, ("bucket", "value")) for row in array(source, "history", 576)]
    signals = [sanitize_row(row, ("asset", "signal", "observed_at", "expires_at", "score"))
               for row in array(source, "signals")]
    return {
        "account": {key: account[key] for key in METRICS if is_number(account.get(key))},
        "currency": text(source.get("currency"), 12),
        "max_positions": source["max_positions"] if type(source.get("max_positions")) is int else None,
        "automation": source.get("automation") if type(source.get("automation")) is bool else None,
        "strategies": [item[:60] for item in array(source, "strategies", 32) if isinstance(item, str)],
        "last_trade_at": source.get("last_trade_at") if age(now, source.get("last_trade_at")) is not None else None,
        "history": sorted((point for point in graph if is_number(point.get("value"))
                           and age(now, point.get("bucket")) is not None), key=lambda point: point["bucket"]),
        "signals": [row for row in signals if row.get("asset") and row.get("signal") in SIGNALS
                    and age(now, row.get("observed_at")) is not None
                    and is_number(row.get("expires_at")) and row["expires_at"] > now],
        "positions": [sanitize_row(row, ("asset", "side", "entry", "stake", "pnl", "timestamp", "strategy",
                                         "mark", "stop_loss", "trailing_stop", "leverage", "liquidation", "funding",
                                         "commission", "quantity", "partial_sales"))
                      for row in array(source, "positions")],
        "trades": [sanitize_row(row, ("id", "asset", "pnl", "timestamp", "side", "action", "strategy",
                                      "entry", "exit", "commission", "slippage", "reason"))
                   for row in array(source, "trades")],
        "ai": sanitize_row(rating, fields),
    }


def config_sources(path):
    with Path(path).open("rb") as stream:
        config = tomllib.load(stream)
    markets = config.get("markets", {})
    if not isinstance(markets, dict) or set(markets) - set(MARKETS):
        raise ValueError("Unknown V7 market")
    for source in markets.values():
        for key in ("heartbeat", "snapshot", "freqai_config", "model_dir", "database", "log", "research", "shadow_signals"):
            if key in source and not Path(source[key]).is_absolute():
                raise ValueError(f"V7 {key} path must be absolute")
    return markets


def artifact_research(path, market):
    summary = load_json(path)
    paper_only(summary)
    if summary.get("market") != market or summary.get("promotion") != "HOLD":
        raise ValueError("Invalid shadow research")
    candidates = [sanitize_row(row, ("model", "balanced_accuracy", "net_mean", "net_return", "evaluated_trades"))
                  for row in array(summary, "candidates", 8)]
    return {**sanitize_row(summary, ("status", "version", "trained_at", "rows", "reason")),
            "candidates": candidates}


class MarketSource:
    def __init__(self, market, source, process=read_process, clock=time):
        self.market = market
        self.source = source
        self.process = process
        self.clock = clock
        self.lock = Lock()
        self.checked = None
        self.current = None
        self.last_good = None
        self.last_good_at = None

    def _read(self, now):
        result = {"status": "UNKNOWN", "data_status": "UNAVAILABLE", "data_at": None}
        if self.source is None:
            return {**result, "reason": "SOURCE_UNCONFIGURED"}
        heartbeat = {}
        try:
            if self.market == "freqai" and "heartbeat" not in self.source:
                heartbeat = native_freqai_heartbeat(self.source)
            else:
                heartbeat = load_json(self.source["heartbeat"], 16_384)
            paper_only(heartbeat)
            if heartbeat.get("market") != self.market:
                raise ValueError("Heartbeat market mismatch")
            running, rss = self.process(heartbeat.get("process"))
            beat_age = age(now, heartbeat.get("observed_at"))
            state = heartbeat.get("state")
            result.update(heartbeat_at=heartbeat.get("observed_at") if beat_age is not None else None,
                          rss_bytes=rss)
            if running is False:
                result["status"] = "STOPPED" if self.market == "freqai" else "OFFLINE"
            elif running is None:
                result.update(status="UNKNOWN", reason="PROCESS_UNVERIFIED")
            elif beat_age is None or beat_age > HEARTBEAT_MAX_AGE:
                result.update(status="STALE", reason="HEARTBEAT_OLD")
            elif state in STATES:
                result["status"] = "STALE" if state == "STOPPED" and self.market != "freqai" else state
            if self.market == "freqai" and result["status"] in ACTIVE:
                try:
                    result["log_age_seconds"] = age(now, Path(self.source["log"]).stat().st_mtime)
                except (OSError, KeyError):
                    result["log_age_seconds"] = None
                if result["log_age_seconds"] is None or result["log_age_seconds"] > 300:
                    result.update(status="STALE", reason="LOG_UNVERIFIED_OR_OLD")
        except ModeError:
            raise
        except (OSError, ValueError, KeyError, ImportError, TypeError):
            result["reason"] = "RUNTIME_EVIDENCE_UNAVAILABLE"
        try:
            raw = (local_snapshot(self.source["snapshot_url"]) if "snapshot_url" in self.source
                   else load_json(self.source["snapshot"]))
            paper_only(raw)
            if raw.get("market") != self.market:
                raise ValueError("Snapshot market mismatch")
            stamp = raw.get("observed_at")
            sample_age = age(now, stamp)
            if sample_age is None or sample_age > 120:
                raise ValueError("Snapshot too old")
            if self.last_good_at is not None and stamp < self.last_good_at:
                raise ValueError("Snapshot timestamp moved backwards")
            self.last_good = snapshot_data(raw, now)
            self.last_good_at = stamp
            result["data_status"] = "FRESH"
        except ModeError:
            raise
        except (OSError, HTTPException, ValueError, KeyError, TypeError):
            result["data_status"] = "STALE" if self.last_good else "UNAVAILABLE"

        if self.market == "freqai":
            try:
                result["training"] = freqai_progress(self.source, heartbeat, now)
                if result["status"] != "TRAINING":
                    result["training"]["active_pair"] = None
            except ModeError:
                raise
            except (OSError, ValueError, KeyError, TypeError, AttributeError, sqlite3.Error):
                result["source_note"] = "MODEL_UNAVAILABLE"
            if self.source.get("database"):
                try:
                    config = load_json(self.source["freqai_config"])
                    if config.get("dry_run") is not True or config.get("add_config_files"):
                        raise ModeError("Resolved Freqtrade configuration must confirm dry_run")
                    result["positions"], result["trades"] = freqai_trades(self.source["database"])
                    result["database_status"] = "READY"
                except ModeError:
                    raise
                except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
                    result["database_status"] = "UNAVAILABLE"

        if self.source.get("research"):
            try:
                result["research"] = artifact_research(self.source["research"], self.market)
            except (OSError, ValueError, TypeError, KeyError):
                result["research"] = {"status": "HOLD", "reason": "RESEARCH_UNAVAILABLE"}

        if self.source.get("shadow_signals"):
            try:
                shadow = load_json(self.source["shadow_signals"])
                paper_only(shadow)
                if shadow.get("market") == self.market and shadow.get("scope") == "SHADOW":
                    result["shadow_signals"] = snapshot_data(shadow, now)["signals"]
            except (OSError, ValueError, KeyError, TypeError):
                result["shadow_signals"] = []

        if self.last_good is not None:
            result = {**self.last_good, **result, "data_at": self.last_good_at}
            if result["status"] not in ACTIVE or (self.market == "kaiser" and result["data_status"] != "FRESH"):
                result["data_status"] = "STALE"
            result["limit_verified"] = (result["data_status"] == "FRESH"
                                        and result["max_positions"] == LIMITS.get(self.market)
                                        and self.market in LIMITS)
        return result

    def snapshot(self):
        now = self.clock()
        if self.lock.acquire(blocking=False):
            try:
                if self.checked is None or not 0 <= now - self.checked < 10:
                    try:
                        self.current = self._read(now)
                    except ModeError:
                        self.last_good = self.last_good_at = None
                        self.current = {"status": "ERROR", "data_status": "UNAVAILABLE", "reason": "PAPER_MODE_UNVERIFIED"}
                    except Exception:
                        logging.exception("V7 market read failed for %s", self.market)
                        self.current = {"status": "ERROR", "data_status": "UNAVAILABLE", "reason": "SOURCE_READ_FAILED"}
                    self.checked = now
            finally:
                self.lock.release()
        result = dict(self.current or {"status": "UNKNOWN", "data_status": "UNAVAILABLE"})
        result["age_seconds"] = age(now, result.get("data_at"))
        heartbeat_age = age(now, result.get("heartbeat_at"))
        if result["status"] in ACTIVE | {"WAITING", "RAM HOLD"} and (
            heartbeat_age is None or heartbeat_age > HEARTBEAT_MAX_AGE
        ):
            result.update(status="STALE", reason="HEARTBEAT_OLD",
                          data_status="STALE" if result.get("data_at") else "UNAVAILABLE",
                          limit_verified=False)
        if result["data_status"] == "FRESH" and (result["age_seconds"] is None or result["age_seconds"] > 120):
            result.update(data_status="STALE", limit_verified=False)
        signal_age = 900 if self.market in {"freqai", "kaiser"} else 86_400
        for name in ("signals", "shadow_signals"):
            result[name] = ([row for row in result.get(name, []) if row["expires_at"] > now
                             and (age(now, row["observed_at"]) is not None
                                  and age(now, row["observed_at"]) <= signal_age)]
                            if result["data_status"] == "FRESH" else [])
        return result


class V7:
    def __init__(self, sources):
        self.markets = {name: MarketSource(name, sources.get(name)) for name in MARKETS}

    def dashboard(self):
        return {"mode": "paper", "markets": {name: source.snapshot() for name, source in self.markets.items()}}
