"""Read-only Navy views over paper engine evidence and independently sourced reports."""

import csv
import io
import re
import sqlite3
import subprocess
import tomllib
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from time import monotonic, time

from . import navy_fx, navy_prices
from .navy_ops import Operations
from .v7 import MARKETS, age, array, is_number, load_json, paper_only, sanitize_row

CURRENCY = dict(zip(MARKETS, ("USDT", "USD", "TRY", "USD")))
TARGETS = dict(zip(MARKETS, (20, 30, 20, 20)))
MONEY = ("equity", "starting_capital", "cash", "available_capital", "used_capital", "realized",
         "unrealized", "daily_pnl", "weekly_pnl", "monthly_pnl", "total_pnl", "commission", "slippage")
FLOW = ("collection", "features", "labeling", "data_validation", "training", "backtest", "optimization",
        "validation", "registry", "reporting")
STATES = {"WAITING", "RUNNING", "COMPLETED", "FAILED", "HOLD", "INSUFFICIENT_DATA",
          "PENDING_VALIDATION", "PENDING_RESOURCES", "PENDING_LOCK", "PROMOTION_REJECTED"}
REPORT_FIELDS = {
    "academy": "market stage state started_at finished_at duration rows approved_labels next_run model version",
    "models": "market model version model_type state trained_at train_rows test_rows validation role challenger_of drift",
    "training": "market model version model_type state trained_at train_rows test_rows baseline accuracy precision recall f1 auc pr_auc mae rmse r2 train_loss validation_loss duration data_start data_end purge embargo leakage overfitting net_return validation",
    "learning": "market model state observed_at observations approved_labels learned_samples drift distribution_change accuracy_change lesson",
    "optimization": "market strategy version state trials parameters sharpe profit_factor drawdown net_return costs walk_forward out_of_sample scope",
    "backtests": "market strategy version state timeframe start end capital commission slippage net_return sharpe profit_factor drawdown train_start train_end test_start test_end quality",
    "data": "market source timeframe assets bars missing start end observed_at size_bytes label_candidates approved_labels usable_rows invalid_rows backup_state",
    "quotes": "asset name mint time open high low close mark value volume liquidity market_cap buy_pressure sell_pressure momentum token_age score confidence warning sector signal session",
    "risk": "market strategy exposure daily_loss_limit stop_loss max_drawdown leverage liquidity_risk model_risk",
}
PARTS = {"overview", "portfolio", "markets", "positions", "trades", "risk", "services", "system",
         "events", "reports", "academy", "models", "training", "learning", "optimization", "backtests", "data"}
PAGE_LIMIT = 100
_ERRORS = (OSError, ValueError, KeyError, TypeError, AttributeError, sqlite3.Error, ImportError, subprocess.SubprocessError)


def config_navy(path):
    with Path(path).open("rb") as stream:
        config = tomllib.load(stream).get("navy", {})
    for key in (*REPORT_FIELDS, "fx", "shared_lock"):
        if key in config and not Path(config[key]).is_absolute():
            raise ValueError(f"Navy {key} path must be absolute")
    quotes = config.get("market_quotes", {})
    if not isinstance(quotes, dict) or set(quotes) - set(MARKETS):
        raise ValueError("Unknown Navy quote market")
    if any(not Path(path).is_absolute() for path in quotes.values()):
        raise ValueError("Navy market quote path must be absolute")
    return config


def envelope(value, now, source, status=None, observed_at=None):
    seconds = age(now, observed_at)
    return {"data": value, "source": source, "observed_at": observed_at if seconds is not None else None,
            "age_seconds": seconds, "data_status": status or ("UNAVAILABLE" if value is None else "RECORDED")}


class Cached:
    def __init__(self, callback, ttl):
        self.callback, self.ttl = callback, ttl
        self.lock = Lock()
        self.until = 0
        self.value = None

    def read(self):
        if monotonic() >= self.until and self.lock.acquire(False):
            try:
                if monotonic() >= self.until:
                    try:
                        self.value = self.callback()
                    except _ERRORS:
                        self.value = None
                    self.until = monotonic() + self.ttl
            finally:
                self.lock.release()
        return self.value


def read_report(path, topic, clock):
    if path is None:
        return None
    raw = load_json(path)
    paper_only(raw)
    observed = raw.get("observed_at")
    if age(clock(), observed) is None or raw.get("kind") != topic:
        raise ValueError("Report identity not verified")
    records = []
    for row in array(raw, "rows", 600):
        clean = sanitize_row(row, REPORT_FIELDS[topic].split())
        if topic in {"models", "training"}:
            if clean.get("model_type") != "classification":
                for key in ("accuracy", "precision", "recall", "f1", "auc", "pr_auc"):
                    clean.pop(key, None)
            if clean.get("market") == "kaiser" and clean.get("model_type") == "classification":
                accuracy, baseline = clean.get("accuracy"), clean.get("baseline")
                if is_number(accuracy) and is_number(baseline) and accuracy < baseline:
                    clean["validation"] = "FAILED"
            clean["automatic_promotion"] = False
        records.append(clean)
    provider = raw.get("provider")
    return observed, records, provider[:80] if isinstance(provider, str) else topic


def market_view(market, data, now):
    result = dict(data)
    result.update(market=market, expected_currency=CURRENCY[market], target_positions=TARGETS[market],
                  source="Paper motoru anlık görüntüsü", currency_verified=data.get("currency") == CURRENCY[market])
    limit = result.get("max_positions")
    result["limit_matches_target"] = limit == TARGETS[market] if type(limit) is int and limit >= 0 else None
    result["age_seconds"] = age(now, result.get("data_at"))
    return result


def all_sum(values):
    return sum(values) if values and all(is_number(value) for value in values) else None


def portfolio(markets, rates, now):
    currency_rates = {currency: navy_fx.rate_at(rates, currency, now) for currency in sorted(set(CURRENCY.values()))}
    per_market = {}
    series = []
    for name in MARKETS:
        market = markets[name]
        usable = market["data_status"] == "FRESH" and market["currency_verified"]
        account = market.get("account", {}) if usable else {}
        quote = currency_rates[market["expected_currency"]]
        per_market[name] = {key: account[key] * quote["usd_per_unit"]
                            for key in MONEY if key in account and quote}
        series.append({point["bucket"]: point["value"] for point in market.get("history", ())} if usable else {})
    totals = {key: all_sum([item.get(key) for item in per_market.values()]) for key in MONEY}
    history = []
    for bucket in sorted(set.intersection(*(set(points) for points in series))):
        at = [navy_fx.rate_at(rates, CURRENCY[name], bucket) for name in MARKETS]
        if all(at):
            history.append({"bucket": bucket, "value": sum(points[bucket] * rate["usd_per_unit"]
                           for points, rate in zip(series, at))})
    peak = None
    drawdowns = []
    for point in history:
        value = point["value"]
        peak = value if peak is None else max(value, peak)
        if peak > 0:
            drawdowns.append((peak - value) / peak)
    evidence = [market.get("account", {}) if market["data_status"] == "FRESH" else {} for market in markets.values()]
    eligible = all(item.get("closed_trade_count", -1) >= item.get("win_count", 0) >= 0 for item in evidence)
    closed = all_sum([item.get("closed_trade_count") for item in evidence]) if eligible else None
    wins = all_sum([item.get("win_count") for item in evidence]) if eligible else None
    return {"currency": "USD", "totals": totals, "rates": currency_rates, "allocation": per_market,
            "win_rate": wins / closed if wins is not None and closed else None,
            "history": history, "drawdown": max(drawdowns, default=None) if len(history) >= 2 else None,
            "open_positions": all_sum([m.get("account", {}).get("open_positions")
                                       if m["data_status"] == "FRESH" else None for m in markets.values()]),
            "trade_count": all_sum([m.get("account", {}).get("trade_count")
                                   if m["data_status"] == "FRESH" else None for m in markets.values()])}


def risk_view(markets):
    rows = []
    for market in markets.values():
        limit = market.get("max_positions")
        fields = ("open_positions", "exposure", "daily_loss_limit", "daily_pnl", "used_capital",
                  "max_drawdown")
        row = {key: market.get("account", {}).get(key) for key in fields}
        rows.append({**row, "market": market["market"], "currency": market.get("currency"),
                     "max_positions": limit, "target_positions": market["target_positions"],
                     "limit_matches_target": market["limit_matches_target"], "data_status": market["data_status"],
                     "over_limit": (row["open_positions"] > limit if market["data_status"] == "FRESH"
                                    and is_number(row["open_positions"]) and is_number(limit) else None)})
    current = [item["max_positions"] if item["data_status"] == "FRESH" else None for item in rows]
    return {"markets": rows, "target_capacity": sum(TARGETS.values()), "verified_capacity": all_sum(current),
            "live_orders": False}


def row_time(row):
    stamp = row.get("timestamp")
    if is_number(stamp):
        return stamp
    if isinstance(stamp, str):
        try:
            parsed = datetime.fromisoformat(stamp)
        except ValueError:
            return None
        if parsed.tzinfo:
            return parsed.timestamp()
        if row.get("market") == "freqai":
            return parsed.replace(tzinfo=timezone.utc).timestamp()
    return None


def table(markets, section, params, now):
    chosen = params.get("market", [""])[0]
    needle = params.get("q", [""])[0][:120].casefold()
    side = params.get("side", [""])[0]
    strategy = params.get("strategy", [""])[0][:120].casefold()
    pnl = params.get("pnl", [""])[0]
    days = bounded(params, "days", 0, 0, 3650)
    rows = []
    for name, sample in markets.items():
        if chosen and name != chosen:
            continue
        for row in sample.get(section, ()):
            value = row.get("pnl")
            enriched = {**row, "market": name, "currency": sample.get("currency"), "data_status": sample["data_status"]}
            stamp = row_time(enriched)
            if (needle not in str(row.get("asset", "")).casefold() or (side and row.get("side") != side)
                    or strategy not in str(row.get("strategy", "")).casefold()
                    or (pnl == "profit" and (not is_number(value) or value <= 0))
                    or (pnl == "loss" and (not is_number(value) or value >= 0))
                    or (days and (stamp is None or now - stamp > days * 86400))):
                continue
            rows.append(enriched)
    rows.sort(key=lambda item: row_time(item) or 0, reverse=True)
    return paginate(rows, params)


def bounded(params, key, default, lower, upper):
    raw = params.get(key, [""])[0]
    return max(lower, min(upper, int(raw))) if re.fullmatch(r"\d{1,6}", raw, re.ASCII) else default


def paginate(rows, params):
    page = bounded(params, "page", 1, 1, 10000)
    size = bounded(params, "limit", 25, 1, PAGE_LIMIT)
    start = (page - 1) * size
    return {"rows": rows[start:start + size], "page": page, "limit": size, "sample_count": len(rows)}


class EventStore:
    """A separate panel-owned journal. The source ledgers are read-only."""

    def __init__(self, directory):
        self.path = directory / "navy-events.sqlite3" if directory is not None else None

    def read(self, risks, markets, resources, lock, now):
        rows = []
        if self.path is None:
            return None
        for row in risks["markets"]:
            market = row["market"]
            if row["over_limit"]:
                rows.append((f"{market}:limit", market, "POSITION_LIMIT", now))
            if row["data_status"] == "STALE":
                rows.append((f"{market}:stale", market, "STALE_SOURCE", now))
            if markets[market]["status"] in {"OFFLINE", "ERROR"}:
                rows.append((f"{market}:offline", market, "ENGINE_UNAVAILABLE", now))
            if row["data_status"] == "FRESH":
                for trade in markets[market].get("trades", ()):
                    stamp = row_time({**trade, "market": market})
                    identifier = trade.get("id")
                    if identifier is not None and stamp is not None:
                        rows.append((f"{market}:trade:{identifier}", market, "PAPER_TRADE", stamp))
        if resources and resources["ram_percent"] >= 85:
            rows.append(("vps:ram", None, "RAM_LIMIT", now))
        if resources and resources["disk_free"] < 5 * 1024**3:
            rows.append(("vps:disk", None, "DISK_LIMIT", now))
        if lock["status"] == "PRESENT":
            rows.append(("academy:lock", None, "LOCK_PRESENT", now))
        with closing(sqlite3.connect(self.path, timeout=.25)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS events (
                id TEXT PRIMARY KEY, market TEXT, type TEXT, first_at REAL, last_at REAL)""")
            db.executemany("""INSERT INTO events VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET last_at=excluded.last_at WHERE last_at < excluded.last_at""",
                           [(*row, row[3]) for row in rows])
            return [{"market": market, "type": event, "first_at": first, "last_at": last}
                    for market, event, first, last in db.execute(
                        "SELECT market, type, first_at, last_at FROM events ORDER BY last_at DESC LIMIT 250")]


class Navy:
    def __init__(self, v7, config=None, directory=None, *, operations=True, clock=time):
        self.v7 = v7
        self.config = config or {}
        self.clock = clock
        resources = Operations(self.config, directory, operations)
        self.ops = resources
        self.fx = Cached(lambda: navy_fx.normalized(navy_fx.series(self.config), clock), 120)
        self.resources = Cached(resources.resources, 30)
        self.services = Cached(resources.services, 60)
        self.reports = {name: Cached(lambda name=name: read_report(self.config.get(name), name, clock), 30)
                        for name in REPORT_FIELDS}
        self.quotes = {name: Cached(lambda name=name: self.read_quotes(name), 30) for name in MARKETS}
        self.events = EventStore(directory)

    def read_quotes(self, name):
        path = self.config.get("market_quotes", {}).get(name)
        if path:
            return read_report(path, "quotes", self.clock)
        if name == "freqai" and self.config.get("public_binance") is True:
            return navy_prices.binance_futures(self.clock)
        return None

    def report(self, topic, now, cache=None):
        result = (cache or self.reports[topic]).read()
        if result is None:
            return envelope(None, now, topic)
        stamp, rows, source = result
        freshness = "FRESH" if topic == "quotes" and age(now, stamp) <= 120 else (
            "STALE" if topic == "quotes" else "RECORDED")
        return envelope(rows, now, source, freshness, stamp)

    def academy(self, now):
        report = self.report("academy", now)
        rows = report["data"] or []
        by_stage = {row.get("stage"): row for row in rows if not row.get("market")}
        return {**report, "data": {"name": "Merkezi AI Akademi V5", "automatic_promotion": False,
                "workflow": [{"stage": stage, **by_stage.get(stage, {}),
                              "state": by_stage.get(stage, {}).get("state") if
                              by_stage.get(stage, {}).get("state") in STATES else None} for stage in FLOW],
                "records": rows, "shared_lock": self.ops.shared_lock(now)}}

    def read(self, part, params):
        now = self.clock()
        if part == "academy":
            return self.academy(now)
        if part == "system":
            resources = self.resources.read()
            data = {**(resources or {}), "shared_lock": self.ops.shared_lock(now)}
            return envelope(data, now, "Sistem ölçümü", "FRESH" if resources else "UNAVAILABLE",
                            (resources or {}).get("observed_at"))
        if part == "services":
            rows = self.services.read()
            return envelope(rows, now, "Windows Task Scheduler", "RECORDED" if rows else "UNAVAILABLE")
        if part in REPORT_FIELDS and part != "risk":
            return self.report(part, now)
        markets = {name: market_view(name, item, now) for name, item in self.v7.dashboard()["markets"].items()}
        if part.startswith("markets/"):
            name = part.split("/", 1)[1]
            item = markets[name]
            if name == "kaiser" and "research" not in item:
                item["historical_research"] = {"source": "Kullanıcının bildirdiği son araştırma",
                                               "train_rows": 173, "test_rows": 63, "accuracy": .7778,
                                               "auc": .4537, "baseline": .8254, "validation": "FAILED",
                                               "automatic_promotion": False}
            return {**envelope(item, now, item["source"], item["data_status"], item.get("data_at")),
                    "quotes": self.report("quotes", now, self.quotes[name])}
        if part == "markets":
            return envelope(markets, now, "Paper motorları", "MIXED")
        if part in {"positions", "trades"}:
            return envelope(table(markets, part, params, now), now, "Paper defterleri",
                            "MIXED" if any(m.get("data_at") or m.get("database_status") == "READY"
                                           for m in markets.values()) else "UNAVAILABLE")
        risks = risk_view(markets)
        if part == "risk":
            return {**envelope(risks, now, "Paper risk konfigürasyonu", "MIXED"),
                    "research": self.report("risk", now)}
        if part in {"events", "overview"}:
            try:
                events = self.events.read(risks, markets, self.resources.read(), self.ops.shared_lock(now), now)
            except (sqlite3.Error, OSError):
                events = None
            if part == "events":
                return envelope(paginate(events, params) if events is not None else None, now, "Panel olay günlüğü")
        combined = portfolio(markets, self.fx.read() or {}, now)
        if part == "portfolio":
            return envelope(combined, now, "Paper portföyleri ve USD kurları",
                            "FRESH" if combined["totals"]["equity"] is not None else "UNAVAILABLE")
        if part == "reports":
            days = bounded(params, "days", 1, 1, 31)
            sampled = table(markets, "trades", {**params, "limit": [str(PAGE_LIMIT)], "days": [str(days)]}, now)
            field = {1: "daily_pnl", 7: "weekly_pnl", 30: "monthly_pnl"}.get(days)
            return envelope({"days": days, "currency": "USD", "period_pnl": combined["totals"].get(field),
                             "trades": sampled}, now, "Paper dönem özetleri ve işlem örneklemi",
                            "MIXED" if any(m.get("data_at") for m in markets.values()) else "UNAVAILABLE")
        fresh = [m["data_at"] for m in markets.values() if m["data_status"] == "FRESH" and m.get("data_at")]
        return envelope({"mode": "paper", "live_orders": False, "markets": markets,
                         "portfolio": combined, "academy": self.academy(now),
                         "risk": risks, "system": self.resources.read(), "events": (events or [])[:5]},
                        now, "Paper motorları ve Akademi kayıtları", "MIXED" if fresh else "UNAVAILABLE",
                        max(fresh, default=None))


def report_csv(report):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    data = report["data"]
    writer.writerow(["days", "period_pnl", "currency", "sample_count"])
    writer.writerow([data["days"], data["period_pnl"], data["currency"], data["trades"]["sample_count"]])
    columns = ("market", "asset", "timestamp", "pnl", "currency", "data_status")
    writer.writerow(columns)
    def safe(cell):
        if isinstance(cell, str) and (cell[:1] in ("\t", "\r", "\n") or cell.lstrip().startswith(("=", "+", "-", "@"))):
            return "'" + cell
        return cell

    for row in data["trades"]["rows"]:
        writer.writerow([safe(row.get(name)) for name in columns])
    return buffer.getvalue()
