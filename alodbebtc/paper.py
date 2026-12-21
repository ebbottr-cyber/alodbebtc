import json
import os
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import asdict
from decimal import Decimal
from time import time

from .bealod import PRICE_MAX_AGE
from .pump_swap import can_follow

D = Decimal
ZERO = D(0)
STALE_SECONDS = 18
CASH_STEP = D("0.00000001")

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    engine TEXT PRIMARY KEY, seed TEXT NOT NULL, cash TEXT NOT NULL,
    realized TEXT NOT NULL DEFAULT '0'
);
CREATE TABLE IF NOT EXISTS positions (
    engine TEXT NOT NULL, asset TEXT NOT NULL, symbol TEXT NOT NULL, pair TEXT NOT NULL,
    direction TEXT NOT NULL CHECK(direction IN ('long', 'short')),
    entry TEXT NOT NULL, qty TEXT NOT NULL, margin TEXT NOT NULL,
    open_fee TEXT NOT NULL, stop TEXT NOT NULL, target TEXT, expires INTEGER,
    opened INTEGER NOT NULL, cycle INTEGER NOT NULL, mark TEXT, marked INTEGER,
    maintenance_floor TEXT NOT NULL,
    PRIMARY KEY(engine, asset)
);
CREATE TABLE IF NOT EXISTS fills (
    id INTEGER PRIMARY KEY, engine TEXT NOT NULL, asset TEXT NOT NULL, symbol TEXT NOT NULL,
    action TEXT NOT NULL CHECK(action IN ('Açılış', 'Kapanış')), direction TEXT NOT NULL,
    price TEXT NOT NULL, qty TEXT NOT NULL, fee TEXT NOT NULL, pnl TEXT,
    reason TEXT NOT NULL, ts INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS fills_engine_time ON fills(engine, ts);
CREATE TABLE IF NOT EXISTS equity (
    engine TEXT NOT NULL, bucket INTEGER NOT NULL, value TEXT NOT NULL,
    PRIMARY KEY(engine, bucket)
);
CREATE TABLE IF NOT EXISTS market_state (
    engine TEXT PRIMARY KEY, status TEXT NOT NULL, detail TEXT NOT NULL,
    updated INTEGER NOT NULL, watch TEXT NOT NULL
);
"""


V3_SCHEMA = """
CREATE TABLE strategy_decisions (
    engine TEXT NOT NULL, observed INTEGER NOT NULL, asset TEXT NOT NULL, snapshot TEXT NOT NULL,
    PRIMARY KEY(engine, observed, asset)
);
CREATE TABLE price_observations (
    engine TEXT NOT NULL, asset TEXT NOT NULL, ts INTEGER NOT NULL, pair TEXT NOT NULL,
    observed INTEGER NOT NULL, source TEXT NOT NULL, bid TEXT NOT NULL, ask TEXT NOT NULL,
    liquidity TEXT, price TEXT NOT NULL, PRIMARY KEY(engine, asset, ts, pair)
);
CREATE TABLE ledger_baselines (
    engine TEXT PRIMARY KEY, through_fill INTEGER NOT NULL, cash TEXT NOT NULL,
    margin TEXT NOT NULL, realized TEXT NOT NULL, fees TEXT NOT NULL
);
CREATE TABLE ledger_events (
    fill_id INTEGER PRIMARY KEY REFERENCES fills(id), engine TEXT NOT NULL, cash TEXT NOT NULL,
    margin TEXT NOT NULL, realized TEXT NOT NULL, fee TEXT NOT NULL, entry_fee TEXT NOT NULL
);
CREATE INDEX ledger_events_engine ON ledger_events(engine, fill_id);
"""
V4_SCHEMA = """
CREATE TABLE pump_events (
    mint TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('create', 'migrate')), signature TEXT NOT NULL,
    seen INTEGER NOT NULL, pool TEXT, creator TEXT, curve TEXT,
    PRIMARY KEY(mint, kind, signature)
);
CREATE INDEX pump_events_seen ON pump_events(seen DESC);
"""
V5_SCHEMA = """
CREATE TABLE counterfactuals (
    asset TEXT NOT NULL, pair TEXT NOT NULL, started INTEGER NOT NULL, due INTEGER NOT NULL,
    symbol TEXT NOT NULL, basis TEXT NOT NULL, reason TEXT NOT NULL, evaluated INTEGER, later_price TEXT,
    PRIMARY KEY(asset, pair, due)
);
CREATE INDEX counterfactuals_due ON counterfactuals(due);
"""
V6_SCHEMA = """
CREATE TABLE position_pool_transitions (
    asset TEXT NOT NULL, opened INTEGER NOT NULL, old_pair TEXT NOT NULL, new_pair TEXT NOT NULL,
    observed INTEGER NOT NULL, verified_slot INTEGER NOT NULL, PRIMARY KEY(asset, opened, new_pair)
);
"""
COUNTERFACTUAL_WINDOW = 300
CHART_RETENTION = 2 * 86400
DB_ID = 0x41425443
DB_VERSION = 6


class Paper:
    def __init__(self, path, risks, *, read_only=False):
        self.path = path
        self.risks = risks
        self.read_only = read_only
        if read_only:
            with closing(self.connect()) as db:
                if self.check_schema(db) != DB_VERSION:
                    raise ValueError("V7 monitor requires an existing compatible paper ledger")
            return
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with closing(self.connect()) as db, db:
            version = self.check_schema(db)
            if version == 0:
                db.executescript("BEGIN IMMEDIATE;\n" + SCHEMA + V3_SCHEMA + V4_SCHEMA + V5_SCHEMA + V6_SCHEMA +
                                 f"\nPRAGMA application_id={DB_ID}; PRAGMA user_version={DB_VERSION}; COMMIT;")
            elif version < DB_VERSION:
                db.executescript("BEGIN IMMEDIATE;\n" + (V3_SCHEMA if version < 3 else "") +
                                 (V4_SCHEMA if version < 4 else "") + (V5_SCHEMA if version < 5 else "") + V6_SCHEMA +
                                 ("UPDATE positions SET mark=NULL, marked=NULL WHERE engine='bealod';\n"
                                  if version == 1 else "") +
                                 f"PRAGMA user_version={DB_VERSION}; COMMIT;")
            db.execute("PRAGMA journal_mode=WAL")
            db.executemany("INSERT OR IGNORE INTO accounts(engine, seed, cash) VALUES (?, ?, ?)",
                           [(engine, str(risk.capital), str(risk.capital)) for engine, risk in risks.items()])
            db.execute("CREATE INDEX IF NOT EXISTS fills_engine_asset ON fills(engine, asset, id)")
            db.execute("CREATE INDEX IF NOT EXISTS pump_events_creator ON pump_events(creator, kind, mint)")
            for account in db.execute("SELECT * FROM accounts").fetchall():
                engine = account["engine"]
                if db.execute("SELECT 1 FROM ledger_baselines WHERE engine=?", (engine,)).fetchone():
                    continue
                margin = self.money_sum(db, "SELECT margin FROM positions WHERE engine=?", (engine,))
                fees = self.money_sum(db, "SELECT fee FROM fills WHERE engine=?", (engine,))
                last = db.execute("SELECT COALESCE(MAX(id), 0) FROM fills WHERE engine=?", (engine,)).fetchone()[0]
                db.execute("INSERT INTO ledger_baselines VALUES (?, ?, ?, ?, ?, ?)",
                           (engine, last, account["cash"], str(margin), account["realized"], str(fees)))

    @staticmethod
    def check_schema(db):
        version = db.execute("PRAGMA user_version").fetchone()[0]
        app_id = db.execute("PRAGMA application_id").fetchone()[0]
        if version == 0:
            if app_id or db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                raise ValueError("ALODBEBTC requires a new database")
        elif app_id != DB_ID or not 1 <= version <= DB_VERSION:
            raise ValueError("ALODBEBTC database identity or schema mismatch")
        return version

    def save_pump_event(self, event):
        with self.write() as db:
            db.execute("INSERT OR IGNORE INTO pump_events VALUES (?, ?, ?, ?, ?, ?, ?)",
                       (event.mint, event.kind, event.signature, event.seen, event.pool, event.creator, event.curve))

    def pump_candidates(self):
        now = int(time())
        cutoff = now - 86400
        with closing(self.connect()) as db:
            # Keep usable history as well as discovering fresh launches.
            selected = {}
            for kind, before, limit in (("migrate", now, 8), ("create", now - 900, 8), ("create", now, 20)):
                for row in db.execute("""
                    SELECT mint, MAX(seen) AS last_seen FROM pump_events
                    WHERE kind=? AND seen BETWEEN ? AND ?
                    GROUP BY mint ORDER BY last_seen DESC, mint LIMIT ?
                    """, (kind, cutoff, before, limit)):
                    selected.setdefault(row["mint"], None)
                    if len(selected) == 20:
                        break
                if len(selected) == 20:
                    break
            if not selected:
                return {}
            placeholders = ",".join("?" for _ in selected)
            rows = db.execute(f"""
                SELECT * FROM pump_events WHERE mint IN ({placeholders}) AND seen>=?
                ORDER BY kind='migrate' DESC, seen DESC, signature
                """, (*selected, cutoff))
            result = {}
            for row in rows:
                item = result.setdefault(row["mint"], dict(row))
                if row["kind"] == "create":
                    item["creator"] = item["creator"] or row["creator"]
                    item["curve"] = item["curve"] or row["curve"]
            creators = sorted({item["creator"] for item in result.values() if item["creator"]})
            if creators:
                placeholders = ",".join("?" for _ in creators)
                history = {row["creator"]: dict(row) for row in db.execute(f"""
                    SELECT c.creator,
                           COUNT(DISTINCT c.mint) AS observed_launches,
                           COUNT(DISTINCT m.mint) AS observed_graduations
                    FROM pump_events c
                    LEFT JOIN pump_events m ON m.mint=c.mint AND m.kind='migrate'
                    WHERE c.kind='create' AND c.creator IN ({placeholders})
                    GROUP BY c.creator
                    """, creators)}
                for item in result.values():
                    if item["creator"] in history:
                        item["creator_history"] = history[item["creator"]]
            return {mint: result[mint] for mint in selected if mint in result}

    def counterfactual_targets(self):
        now = int(time())
        with closing(self.connect()) as db:
            rows = db.execute("""
                SELECT asset, pair, MIN(due) AS next_due FROM counterfactuals
                WHERE evaluated IS NULL AND due BETWEEN ? AND ?
                GROUP BY asset, pair ORDER BY next_due LIMIT 4
                """, (now - COUNTERFACTUAL_WINDOW, now + 45))
            targets = {}
            for row in rows:
                targets.setdefault(row["asset"], row["pair"])
            return targets

    @staticmethod
    def observe_counterfactuals(db, quotes, signals, watch, held):
        for quote in quotes:
            observed = quote.source_at
            db.execute("""
                UPDATE counterfactuals SET evaluated=?, later_price=?
                WHERE asset=? AND pair=? AND evaluated IS NULL AND due BETWEEN ? AND ?
                """, (observed, str(quote.mid), quote.asset, quote.pair,
                      observed - COUNTERFACTUAL_WINDOW, observed))
            row = watch.get(quote.asset, {})
            strategy = row.get("strategy") or {}
            if (quote.asset in held or quote.asset in signals or row.get("research_only")
                    or not strategy or quote.mid <= 0):
                continue
            if db.execute("""
                SELECT 1 FROM counterfactuals WHERE asset=? AND pair=? AND due BETWEEN ? AND ? LIMIT 1
                """, (quote.asset, quote.pair, observed, observed + 3600)).fetchone():
                continue
            reason = row.get("risk_status") if strategy.get("eligible") else strategy.get("reason")
            db.executemany("""
                INSERT OR IGNORE INTO counterfactuals (asset, pair, started, due, symbol, basis, reason)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """, [(quote.asset, quote.pair, observed, observed + horizon, quote.symbol,
                       str(quote.mid), reason or "Giriş koşulu oluşmadı") for horizon in (900, 3600)])

    def counterfactuals(self):
        now = int(time())
        with closing(self.connect()) as db:
            rows = []
            for sample in db.execute("SELECT * FROM counterfactuals ORDER BY due DESC LIMIT 100"):
                item = dict(sample)
                if item["evaluated"] is not None:
                    item["status"] = "Gerçek fiyat gözlendi"
                    item["change_pct"] = (D(item["later_price"]) / D(item["basis"]) - 1) * 100
                elif now > item["due"] + COUNTERFACTUAL_WINDOW:
                    item["status"] = "Pencerede doğrulanmış fiyat bulunmadı"
                else:
                    item["status"] = "Fiyat gözlemi bekleniyor"
                rows.append(item)
            return rows

    def strategy_stats(self):
        with closing(self.connect()) as db:
            return {
                "decisions": db.execute(
                    "SELECT COUNT(*) FROM strategy_decisions WHERE engine='bealod'"
                ).fetchone()[0],
                "paper_closes": db.execute(
                    "SELECT COUNT(*) FROM fills WHERE engine='bealod' AND action='Kapanış'"
                ).fetchone()[0],
            }

    def chart(self, engine, asset):
        cutoff = int(time()) - CHART_RETENTION
        with closing(self.connect()) as db:
            points = [dict(row) for row in db.execute("""
                SELECT ts, pair, price FROM price_observations
                WHERE engine=? AND asset=? AND ts>=? ORDER BY ts, pair
                """, (engine, asset, cutoff))]
            fills = [dict(row) for row in db.execute("""
                SELECT ts, action, direction, price, qty, pnl FROM fills
                WHERE engine=? AND asset=? AND ts>=? ORDER BY ts, id
                """, (engine, asset, cutoff))]
        return {"points": points, "fills": fills}

    @staticmethod
    def backup(source, destination):
        if not source.is_file():
            raise ValueError("Yedeklenecek paper defteri bulunamadı")
        with closing(sqlite3.connect(source, timeout=5)) as current:
            current.execute("PRAGMA query_only=ON")
            Paper.check_schema(current)
            fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(fd)
            try:
                with closing(sqlite3.connect(destination)) as backup:
                    current.backup(backup)
            except Exception:
                destination.unlink(missing_ok=True)
                raise

    def connect(self):
        target = self.path.resolve().as_uri() + "?mode=ro" if self.read_only else self.path
        db = sqlite3.connect(target, timeout=.25 if self.read_only else 5, uri=self.read_only)
        if self.read_only:
            db.execute("PRAGMA query_only=ON")
        db.row_factory = sqlite3.Row
        return db

    @contextmanager
    def write(self):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    def positions(self, engine):
        with closing(self.connect()) as db:
            return dict(db.execute("SELECT asset, pair FROM positions WHERE engine=?", (engine,)).fetchall())

    @staticmethod
    def follow_pool(db, engine, position, quote, qty, now):
        evidence = quote.transition
        if (engine != "bealod" or not evidence or evidence.slot <= 0 or evidence.from_pair != position["pair"]
                or qty > evidence.max_exit_qty
                or not can_follow(position["asset"], evidence.counter_mint, position["pair"], quote.pair)):
            return False
        db.execute("INSERT INTO position_pool_transitions VALUES (?, ?, ?, ?, ?, ?)",
                   (position["asset"], position["opened"], position["pair"], quote.pair, now, evidence.slot))
        db.execute("UPDATE positions SET pair=? WHERE engine=? AND asset=?",
                   (quote.pair, engine, position["asset"]))
        return True

    @staticmethod
    def fill_price(quote, buy, notional):
        if quote.liquidity is None:
            return quote.ask if buy else quote.bid
        impact = min(D("0.20"), D("0.003") + 2 * notional / max(quote.liquidity, D(1)))
        return quote.mid * (1 + impact if buy else 1 - impact)

    @staticmethod
    def mark(position, price):
        sign = 1 if position["direction"] == "long" else -1
        raw = (price - D(position["entry"])) * D(position["qty"]) * sign
        return max(ZERO, D(position["margin"]) + raw)

    def step(self, engine, quotes, signals, now, interval, warming=False, watch=None):
        source_age = PRICE_MAX_AGE if engine == "bealod" else 15
        quotes = [quote for quote in quotes if 0 <= now - quote.observed <= STALE_SECONDS
                  and quote.source_at is not None and 0 <= now - quote.source_at <= source_age
                  and (engine != "bealod" or (quote.liquidity is not None and quote.liquidity > 0))]
        prices = {quote.asset: quote for quote in quotes}
        risk = self.risks[engine]
        with self.write() as db:
            previous = db.execute("SELECT updated FROM market_state WHERE engine=?", (engine,)).fetchone()
            if previous and previous["updated"] >= now:
                return
            account = db.execute("SELECT * FROM accounts WHERE engine=?", (engine,)).fetchone()
            cash, realized, seed = (D(account[key]) for key in ("cash", "realized", "seed"))
            opened = {row["asset"]: row for row in db.execute(
                "SELECT * FROM positions WHERE engine=?", (engine,))}
            held = set(opened)
            closed = set()
            unavailable = set()
            for asset, row in list(opened.items()):
                quote = prices.get(asset)
                qty = D(row["qty"])
                sufficient = quote is not None and (
                    engine != "bealod" or (
                        qty * quote.mid <= quote.liquidity * D("0.005")
                        and (quote.transition is None or (quote.transition.sell_until is not None
                             and now <= quote.transition.sell_until and qty <= quote.transition.max_exit_qty))
                    )
                )
                if not sufficient or (quote.pair != row["pair"] and not self.follow_pool(db, engine, row, quote, qty, now)):
                    unavailable.add(asset)
                    if engine == "bealod":
                        db.execute("UPDATE positions SET mark=NULL, marked=NULL WHERE engine=? AND asset=?",
                                   (engine, asset))
                    continue
                exit_price = self.fill_price(quote, row["direction"] == "short", qty * quote.mid)
                signal = signals.get(asset)
                reason = self.exit_reason(row, exit_price, signal, now)
                if reason:
                    fee = (qty * exit_price * risk.fee).quantize(CASH_STEP)
                    exit_value = self.mark(row, exit_price).quantize(CASH_STEP)
                    effective_fee = min(fee, exit_value)
                    proceeds = exit_value - effective_fee
                    pnl = proceeds - D(row["margin"]) - D(row["open_fee"])
                    cash += proceeds
                    realized += pnl
                    self.record(db, engine, row, "Kapanış", exit_price, qty, effective_fee, pnl, reason, now,
                                cash=proceeds, margin=-D(row["margin"]), entry_fee=D(row["open_fee"]))
                    db.execute("DELETE FROM positions WHERE engine=? AND asset=?", (engine, asset))
                    closed.add(asset)
                else:
                    db.execute("UPDATE positions SET mark=?, marked=? WHERE engine=? AND asset=?",
                               (str(exit_price), quote.source_at if engine == "bealod" else quote.observed, engine, asset))
            for asset in closed:
                del opened[asset]

            midnight = now // 86400 * 86400
            daily_realized = sum((D(row[0]) for row in db.execute(
                "SELECT pnl FROM fills WHERE engine=? AND ts>=? AND pnl IS NOT NULL", (engine, midnight)
            )), ZERO)
            missing_prices = bool(unavailable)
            risk_stop = daily_realized <= -(seed * risk.daily_loss_fraction)
            armed = not (risk.paused or risk_stop or missing_prices)
            margin_used = sum((D(row["margin"]) for row in opened.values()), ZERO)
            last_actions = {row["asset"]: row["latest"] for row in db.execute(
                "SELECT asset, MAX(ts) AS latest FROM fills WHERE engine=? AND ts>=? AND (?=0 OR action='Açılış') GROUP BY asset",
                (engine, now - 86400 if engine == "etre" else now - 300, engine == "etre"),
            )}
            eligible = {quote.asset for quote in quotes if quote.asset in signals
                        and signals[quote.asset].side in {"long", "short"}
                        and (engine != "bealod" or (
                            signals[quote.asset].side == "long" and quote.entry_verified_until is not None
                            and now <= quote.entry_verified_until
                        ))}
            entry_outcomes = {}
            if armed:
                for quote in quotes:
                    if quote.asset not in eligible:
                        continue
                    if quote.asset in opened or quote.asset in closed:
                        entry_outcomes[quote.asset] = "Bu varlığın pozisyonu zaten işlendi"
                        continue
                    signal = signals[quote.asset]
                    if last_actions.get(quote.asset, -1) >= (signal.cycle if engine == "etre" else now - 300):
                        entry_outcomes[quote.asset] = "Paper yeniden giriş bekleme süresi"
                        continue
                    if len(opened) >= risk.max_positions:
                        entry_outcomes[quote.asset] = "Açık pozisyon sınırı"
                        continue
                    margin = min(seed * risk.trade_fraction, seed * risk.exposure_fraction - margin_used,
                                 cash / (1 + risk.fee * risk.leverage)).quantize(D("0.01"), rounding="ROUND_DOWN")
                    if margin < 1:
                        entry_outcomes[quote.asset] = "Yetersiz bakiye veya teminat limiti"
                        continue
                    notional = margin * risk.leverage
                    if quote.liquidity is not None and notional > quote.liquidity * D("0.005"):
                        entry_outcomes[quote.asset] = "Paper işlem büyüklüğü likidite sınırını aşıyor"
                        continue
                    fee = (notional * risk.fee).quantize(CASH_STEP)
                    entry = self.fill_price(quote, signal.side == "long", notional)
                    qty = notional / entry
                    if engine == "bealod" and quote.transition is not None and (
                            quote.transition.sell_until is None or now > quote.transition.sell_until
                            or qty > quote.transition.max_exit_qty):
                        entry_outcomes[quote.asset] = "Paper miktarı için güncel PumpSwap çıkış kanıtı yetersiz"
                        continue
                    expires = now + risk.maximum_hold_minutes * 60 if risk.maximum_hold_minutes else None
                    floor = notional * D("0.005") if engine == "etre" else ZERO
                    db.execute("""INSERT INTO positions VALUES
                                  (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                               (engine, quote.asset, quote.symbol, quote.pair, signal.side, str(entry),
                                str(qty), str(margin), str(fee), str(risk.stop),
                                str(risk.target) if risk.target else None, expires, now, signal.cycle,
                                str(self.fill_price(quote, signal.side == "short", notional)),
                                quote.source_at if engine == "bealod" else quote.observed, str(floor)))
                    self.record(db, engine, {"asset": quote.asset, "symbol": quote.symbol,
                                "direction": signal.side}, "Açılış", entry, qty, fee, None, signal.rule, now,
                                cash=-margin-fee, margin=margin, entry_fee=fee)
                    opened[quote.asset] = {"margin": margin}
                    cash -= margin + fee
                    margin_used += margin
                    entry_outcomes[quote.asset] = "Paper açıldı"
            else:
                if missing_prices:
                    reason = "Mevcut pozisyon fiyatı bekleniyor"
                elif risk_stop:
                    reason = "Günlük gerçekleşen zarar limiti"
                else:
                    reason = "Yeni pozisyon açılışı duraklatıldı"
                entry_outcomes = dict.fromkeys(eligible, reason)

            db.execute("UPDATE accounts SET cash=?, realized=? WHERE engine=?", (str(cash), str(realized), engine))
            status, detail = "ready", "Otomatik paper taraması çalışıyor"
            if not quotes:
                status, detail = "no_data", "Kullanılabilir fiyat bulunamadı"
            elif missing_prices:
                status, detail = "no_data", "Açık pozisyon için geçerli fiyat ve likidite bekleniyor"
            elif risk_stop:
                status, detail = "paused", "Günlük gerçekleşen zarar limiti"
            elif risk.paused:
                status, detail = "paused", "Yeni pozisyon açılışı duraklatıldı"
            elif warming:
                status, detail = "warming", "ETRE için saatlik mum geçmişi bekleniyor"
            if watch is None:
                watch = []
                for quote in quotes:
                    item = asdict(quote)
                    item["price"] = quote.mid
                    item["signal"] = signals[quote.asset].side if quote.asset in signals else None
                    watch.append(item)
            elif engine == "bealod":
                for item in watch:
                    if item["asset"] in unavailable and item["asset"] in prices:
                        item["risk_status"] = "Çıkış için havuz likiditesi yetersiz"
                    if item["asset"] not in prices and item.get("source_at") is not None:
                        item.update(price=None, signal=None, data_status="Fiyatın geçerlilik süresi doldu",
                                    risk_status="Fiyat doğrulanamadı")
                    elif item.get("signal") and item["asset"] not in eligible:
                        item.update(signal=None, risk_status="Satış gözleminin geçerlilik süresi doldu")
                    if item["asset"] in entry_outcomes:
                        item["paper_status"] = entry_outcomes[item["asset"]]
            db.executemany("INSERT OR IGNORE INTO price_observations VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [
                (engine, quote.asset, quote.source_at,
                 quote.pair, quote.observed, "GeckoTerminal + DEX Screener" if engine == "bealod" else "Binance USD-M",
                 str(quote.bid), str(quote.ask), str(quote.liquidity) if quote.liquidity is not None else None,
                 str(quote.mid))
                for quote in quotes
            ])
            if engine == "bealod":
                self.observe_counterfactuals(db, quotes, signals, {item["asset"]: item for item in watch}, held)
            db.executemany("INSERT INTO strategy_decisions VALUES (?, ?, ?, ?)", [
                (engine, now, item["asset"], json.dumps(item, default=str)) for item in watch
            ])
            self.state(db, engine, status, detail, now, watch)
            value = self.equity(db, engine, cash, now, self.mark_age(engine, interval))
            if value is not None:
                db.execute("INSERT OR REPLACE INTO equity VALUES (?, ?, ?)",
                           (engine, now // 300 * 300, str(value)))
                db.execute("DELETE FROM equity WHERE engine=? AND bucket<?", (engine, now - 172800))

    def failed(self, engine, detail, now):
        with self.write() as db:
            prior = db.execute("SELECT updated FROM market_state WHERE engine=?", (engine,)).fetchone()
            if prior is None or prior["updated"] < now:
                if engine == "bealod":
                    db.execute("UPDATE positions SET mark=NULL, marked=NULL WHERE engine=?", (engine,))
                self.state(db, engine, "error", detail, now, [])

    @staticmethod
    def state(db, engine, status, detail, now, watch):
        db.execute("INSERT OR REPLACE INTO market_state VALUES (?, ?, ?, ?, ?)",
                   (engine, status, detail, now, json.dumps(watch, default=str)))

    @staticmethod
    def exit_reason(row, price, signal, now):
        sign = 1 if row["direction"] == "long" else -1
        movement = (price / D(row["entry"]) - 1) * sign
        if D(row["maintenance_floor"]) and Paper.mark(row, price) <= D(row["maintenance_floor"]):
            return "Simüle likidasyon"
        if movement <= -D(row["stop"]):
            return "Zarar durdur"
        if row["target"] and movement >= D(row["target"]):
            return "Kâr al"
        if row["expires"] and now >= row["expires"]:
            return "Süre sınırı"
        if row["engine"] == "etre" and signal and signal.side != row["direction"]:
            return "ETRE yön değişimi"
        return None

    @staticmethod
    def record(db, engine, row, action, price, qty, fee, pnl, reason, now, *, cash, margin, entry_fee):
        cursor = db.execute("""INSERT INTO fills (engine, asset, symbol, action, direction, price, qty, fee, pnl, reason, ts)
                              VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                            (engine, row["asset"], row["symbol"], action, row["direction"], str(price), str(qty),
                             str(fee), str(pnl) if pnl is not None else None, reason, now))
        db.execute("INSERT INTO ledger_events VALUES (?, ?, ?, ?, ?, ?, ?)",
                   (cursor.lastrowid, engine, str(cash), str(margin), str(pnl or ZERO), str(fee), str(entry_fee)))

    @staticmethod
    def money_sum(db, query, params):
        return sum((D(row[0]) for row in db.execute(query, params)), ZERO)

    def reconcile(self):
        result = {}
        with closing(self.connect()) as db, db:
            db.execute("BEGIN")
            for baseline in db.execute("SELECT * FROM ledger_baselines").fetchall():
                engine = baseline["engine"]
                totals = {key: D(baseline[key]) for key in ("cash", "margin", "realized", "fees")}
                invalid = []
                events = db.execute("""
                    SELECT f.id, f.action, f.fee AS fill_fee, f.pnl, e.cash, e.margin, e.realized, e.fee, e.entry_fee
                    FROM fills f LEFT JOIN ledger_events e ON e.fill_id=f.id AND e.engine=f.engine
                    WHERE f.engine=? AND f.id>? ORDER BY f.id
                    """, (engine, baseline["through_fill"]))
                count = 0
                for event in events:
                    count += 1
                    if event["cash"] is None:
                        invalid.append(event["id"])
                        continue
                    cash, margin, pnl, fee, entry_fee = (
                        D(event[key]) for key in ("cash", "margin", "realized", "fee", "entry_fee")
                    )
                    totals["cash"] += cash
                    totals["margin"] += margin
                    totals["realized"] += pnl
                    totals["fees"] += fee
                    opening = event["action"] == "Açılış"
                    valid = (
                        (margin > 0 and cash == -margin-fee and pnl == 0
                         and fee == entry_fee and event["pnl"] is None) if opening else
                        (margin < 0 and cash >= 0 and pnl == cash+margin-entry_fee
                         and event["pnl"] is not None and pnl == D(event["pnl"]))
                    )
                    if not valid or fee != D(event["fill_fee"]) or min(fee, entry_fee) < 0:
                        invalid.append(event["id"])
                account = db.execute("SELECT cash, realized FROM accounts WHERE engine=?", (engine,)).fetchone()
                actual = {
                    "cash": D(account["cash"]), "realized": D(account["realized"]),
                    "margin": self.money_sum(db, "SELECT margin FROM positions WHERE engine=?", (engine,)),
                    "fees": self.money_sum(db, "SELECT fee FROM fills WHERE engine=?", (engine,)),
                }
                invalid_positions = self.position_differences(db, engine)
                result[engine] = {
                    "status": "PASS" if not invalid and not invalid_positions and totals == actual else "FAIL",
                    "invalid_positions": invalid_positions[:50],
                    "from_after_fill": baseline["through_fill"], "checked_fills": count,
                    "invalid_fills": invalid[:50], "calculated": totals, "recorded": actual,
                }
        return result

    @staticmethod
    def position_differences(db, engine):
        positions = {row["asset"]: row for row in db.execute(
            "SELECT * FROM positions WHERE engine=?", (engine,)
        )}
        expected = {row["asset"]: row for row in db.execute("""
            SELECT f.asset, f.price, f.qty, f.direction, f.fee, e.margin
            FROM fills f LEFT JOIN ledger_events e ON e.fill_id=f.id
            WHERE f.action='Açılış' AND f.id IN (
                SELECT MAX(id) FROM fills WHERE engine=? GROUP BY asset
            )
            """, (engine,))}
        invalid = set(positions) ^ set(expected)
        for asset in positions.keys() & expected.keys():
            position, fill = positions[asset], expected[asset]
            if (position["direction"] != fill["direction"] or D(position["qty"]) != D(fill["qty"])
                    or D(position["entry"]) != D(fill["price"]) or D(position["open_fee"]) != D(fill["fee"])
                    or (fill["margin"] is not None and D(position["margin"]) != D(fill["margin"]))):
                invalid.add(asset)
        return sorted(invalid)

    @staticmethod
    def mark_age(engine, interval):
        return PRICE_MAX_AGE if engine == "bealod" else interval + STALE_SECONDS

    @staticmethod
    def equity(db, engine, cash, now, max_age):
        for row in db.execute("SELECT * FROM positions WHERE engine=?", (engine,)):
            if row["mark"] is None or now - row["marked"] > max_age:
                return None
            cash += Paper.mark(row, D(row["mark"]))
        return cash

    def transition_positions(self):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN")
            return {
                engine: {"open_positions": db.execute(
                    "SELECT COUNT(*) FROM positions WHERE engine=?", (engine,)
                ).fetchone()[0]}
                for engine in ("etre", "bealod")
            }

    def dashboard(self, intervals):
        result = {}
        now = int(time())
        with closing(self.connect()) as db, db:
            db.execute("BEGIN")
            for engine, risk in self.risks.items():
                account = dict(db.execute("SELECT * FROM accounts WHERE engine=?", (engine,)).fetchone())
                state = db.execute("SELECT * FROM market_state WHERE engine=?", (engine,)).fetchone()
                status = dict(state) if state else {"status": "warming", "updated": None,
                                                     "detail": "İlk veri okuması bekleniyor", "watch": "[]"}
                status["watch"] = json.loads(status["watch"])
                if state and now - state["updated"] > intervals[engine] + 60:
                    status.update(status="no_data", detail="Piyasa taraması güncel değil", watch=[])
                if engine == "bealod":
                    for item in status["watch"]:
                        source_at = item.get("source_at")
                        if source_at is not None and now - source_at > PRICE_MAX_AGE:
                            item.update(price=None, signal=None, data_status="Fiyatın geçerlilik süresi doldu",
                                        risk_status="Fiyat doğrulanamadı")
                        elif item.get("signal_until") is not None and now > item["signal_until"]:
                            item.update(signal=None, risk_status="Satış gözleminin geçerlilik süresi doldu")
                        elif source_at is None and "data_status" not in item:
                            # A watch row from the previous version has only an unverified DEX price.
                            item.update(dex_price=item.get("price"), price=None, signal=None,
                                        data_status="Doğrulama bekleniyor", risk_status="Giriş kapalı")
                positions = [dict(row) for row in db.execute("SELECT * FROM positions WHERE engine=?", (engine,))]
                max_age = self.mark_age(engine, intervals[engine])
                for row in positions:
                    if row["marked"] is None or now - row["marked"] > max_age:
                        row["mark"] = None
                equity = self.equity(db, engine, D(account["cash"]), now, max_age)
                result[engine] = {
                    "account": account, "equity": equity, "market": status, "positions": positions,
                    "risk": asdict(risk),
                    "fills": [dict(row) for row in db.execute(
                        "SELECT * FROM fills WHERE engine=? ORDER BY id DESC LIMIT 100", (engine,))],
                    "history": [dict(row) for row in db.execute(
                        "SELECT * FROM equity WHERE engine=? AND bucket>=? ORDER BY bucket LIMIT 576",
                        (engine, now - CHART_RETENTION),)],
                }
                if engine == "bealod":
                    result[engine]["decisions"] = [
                        {**json.loads(row["snapshot"]), "decision_at": row["observed"]}
                        for row in db.execute(
                            "SELECT observed, snapshot FROM strategy_decisions WHERE engine='bealod' ORDER BY observed DESC, asset LIMIT 100"
                        )
                    ]
        return result
