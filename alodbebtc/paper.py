import json
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import asdict
from decimal import Decimal
from time import time

from .bealod import PRICE_MAX_AGE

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


class Paper:
    def __init__(self, path, risks):
        self.path = path
        self.risks = risks
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with closing(self.connect()) as db, db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            app_id = db.execute("PRAGMA application_id").fetchone()[0]
            if version != 0 and (app_id != 0x41425443 or version not in {1, 2}):
                raise ValueError("ALODBEBTC database identity or schema mismatch")
            if version == 0:
                if db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                    raise ValueError("ALODBEBTC requires a new database")
                db.executescript("BEGIN IMMEDIATE;\n" + SCHEMA +
                                 "\nPRAGMA application_id=1094865987; PRAGMA user_version=2; COMMIT;")
            if version == 1:
                # V1 marks came from a single source and cannot be used as verified prices.
                db.execute("BEGIN IMMEDIATE")
                db.execute("UPDATE positions SET mark=NULL, marked=NULL WHERE engine='bealod'")
                db.execute("PRAGMA user_version=2")
                db.commit()
            db.execute("PRAGMA journal_mode=WAL")
            db.executemany("INSERT OR IGNORE INTO accounts(engine, seed, cash) VALUES (?, ?, ?)",
                           [(engine, str(risk.capital), str(risk.capital)) for engine, risk in risks.items()])

    def connect(self):
        db = sqlite3.connect(self.path, timeout=5)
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
        quotes = [quote for quote in quotes if 0 <= now - quote.observed <= STALE_SECONDS
                  and (engine != "bealod" or (
                      quote.source_at is not None and 0 <= now - quote.source_at <= PRICE_MAX_AGE
                      and quote.liquidity is not None and quote.liquidity > 0
                  ))]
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
            closed = set()
            unavailable = set()
            for asset, row in list(opened.items()):
                quote = prices.get(asset)
                qty = D(row["qty"])
                if (quote is None or quote.pair != row["pair"]
                        or (engine == "bealod" and qty * quote.mid > quote.liquidity * D("0.005"))):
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
                    self.record(db, engine, row, "Kapanış", exit_price, qty, effective_fee, pnl, reason, now)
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
            if armed:
                for quote in quotes:
                    if quote.asset not in eligible or quote.asset in opened or quote.asset in closed:
                        continue
                    signal = signals[quote.asset]
                    if last_actions.get(quote.asset, -1) >= (signal.cycle if engine == "etre" else now - 300):
                        continue
                    if len(opened) >= risk.max_positions:
                        break
                    margin = min(seed * risk.trade_fraction, seed * risk.exposure_fraction - margin_used,
                                 cash / (1 + risk.fee * risk.leverage)).quantize(D("0.01"), rounding="ROUND_DOWN")
                    if margin < 1:
                        break
                    notional = margin * risk.leverage
                    if quote.liquidity is not None and notional > quote.liquidity * D("0.005"):
                        continue
                    fee = (notional * risk.fee).quantize(CASH_STEP)
                    entry = self.fill_price(quote, signal.side == "long", notional)
                    qty = notional / entry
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
                                "direction": signal.side}, "Açılış", entry, qty, fee, None, signal.rule, now)
                    opened[quote.asset] = {"margin": margin}
                    cash -= margin + fee
                    margin_used += margin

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
    def record(db, engine, row, action, price, qty, fee, pnl, reason, now):
        db.execute("""INSERT INTO fills (engine, asset, symbol, action, direction, price, qty, fee, pnl, reason, ts)
                      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                   (engine, row["asset"], row["symbol"], action, row["direction"], str(price), str(qty),
                    str(fee), str(pnl) if pnl is not None else None, reason, now))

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
                        "SELECT * FROM equity WHERE engine=? ORDER BY bucket", (engine,))],
                }
        return result
