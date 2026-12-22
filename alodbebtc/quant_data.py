"""Bounded public data collection into a separate research SQLite store."""
import argparse
import csv
import hashlib
import io
import re
import sqlite3
from contextlib import closing
from datetime import UTC, date, datetime
from pathlib import Path
from time import monotonic
from urllib.request import urlopen
from zipfile import ZipFile

from .v7 import is_number

SYMBOL = re.compile(r"[A-Z0-9]{5,24}")
KINDS = ("klines", "trades", "aggTrades")
MAX_ZIP = 32 * 1024**2
MAX_EXPANDED = 160 * 1024**2
DB_ID = 0x41425131


def number(value):
    if isinstance(value, bool):
        raise ValueError("Boolean is not numeric market data")
    value = float(value)
    if not is_number(value) or abs(value) > 1e18:
        raise ValueError("Invalid market value")
    return value


def bar(values):
    stamp, opening, high, low, close, quantity = map(number, values)
    if not (stamp.is_integer() and stamp > 0 and 0 < low <= min(opening, close)
            and high >= max(opening, close) and quantity >= 0):
        raise ValueError("Invalid OHLCV")
    return int(stamp), opening, high, low, close, quantity


def fetch(url, size):
    with urlopen(url, timeout=8) as response:
        body = response.read(size + 1)
    if len(body) > size:
        raise ValueError("Binance response exceeds limit")
    return body


def archive(symbol, day, kind, read=fetch):
    if not SYMBOL.fullmatch(symbol) or day >= datetime.now(UTC).date() or kind not in KINDS:
        raise ValueError("Invalid Binance archive selection")
    stem = f"{symbol}-1m-{day}" if kind == "klines" else f"{symbol}-{kind}-{day}"
    directory = f"{symbol}/1m" if kind == "klines" else symbol
    url = f"https://data.binance.vision/data/futures/um/daily/{kind}/{directory}/{stem}.zip"
    checksum = read(url + ".CHECKSUM", 4096).decode("ascii").split()
    body = read(url, MAX_ZIP)
    if len(checksum) != 2 or checksum[1] != stem + ".zip" or hashlib.sha256(body).hexdigest() != checksum[0]:
        raise ValueError("Binance archive integrity check failed")
    start = int(datetime(day.year, day.month, day.day, tzinfo=UTC).timestamp())
    with ZipFile(io.BytesIO(body)) as source:
        members = source.infolist()
        if len(members) != 1 or members[0].filename != stem + ".csv" or members[0].file_size > MAX_EXPANDED:
            raise ValueError("Unexpected Binance archive members")
        with source.open(members[0]) as stream:
            rows = csv.reader(io.TextIOWrapper(stream, encoding="utf-8-sig"))
            for index, row in enumerate(rows):
                if index == 0 and row and row[0].lower() in {"open_time", "id", "agg_trade_id", "trade_id"}:
                    continue
                if index > 3_000_000:
                    raise ValueError("Archive exceeds row limit")
                if kind == "klines":
                    ts = int(row[0])
                    if ts % 60000 or int(row[6]) != ts + 59999:
                        raise ValueError("Invalid one minute candle boundary")
                    record = bar((ts // 1000, *row[1:6]))
                    stamp = record[0]
                else:
                    time_column = 5 if kind == "aggTrades" else 4
                    maker = row[time_column + 1].lower()
                    event_id, price, quantity = int(row[0]), number(row[1]), number(row[2])
                    if maker not in {"true", "false"} or min(price, quantity) <= 0 or event_id < 0:
                        raise ValueError("Invalid Binance trade")
                    milliseconds = int(row[time_column])
                    stamp = milliseconds // 1000
                    record = event_id, milliseconds, price, quantity, int(maker == "true")
                if not start <= stamp < start + 86400:
                    raise ValueError("Archive timestamp outside selected UTC day")
                yield record


def ram_allowed():
    try:
        import psutil
        ram = psutil.virtual_memory()
    except (ImportError, OSError):
        return False
    return ram.percent < 85 and ram.available >= 3072 * 1024**2


def connect(path, *, read_only=True):
    if read_only:
        db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=.25)
    else:
        db = sqlite3.connect(path, timeout=.25)
    try:
        if read_only:
            db.execute("PRAGMA query_only=ON")
        identity = db.execute("PRAGMA application_id").fetchone()[0]
        if identity != DB_ID:
            if read_only or identity != 0:
                raise ValueError("Not a Quant research store")
            db.execute("BEGIN IMMEDIATE")
            if db.execute("PRAGMA application_id").fetchone()[0] != 0 or db.execute(
                "SELECT 1 FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%' LIMIT 1"
            ).fetchone():
                raise ValueError("Existing database belongs to another application")
            db.execute(f"PRAGMA application_id={DB_ID}")
            db.execute("""CREATE TABLE bars (symbol TEXT, stamp INTEGER, opening REAL, high REAL,
                       low REAL, close REAL, volume REAL, PRIMARY KEY (symbol,stamp)) WITHOUT ROWID""")
            db.execute("""CREATE TABLE trades (symbol TEXT, kind TEXT, uid INTEGER, ms INTEGER,
                       price REAL, volume REAL, buyer_maker INTEGER,
                       PRIMARY KEY (symbol,kind,uid)) WITHOUT ROWID""")
            db.execute("CREATE INDEX trades_by_time ON trades (symbol,kind,ms)")
            db.commit()
    except Exception:
        db.close()
        raise
    return db


def ingest(path, symbol, day, kind, fetch_rows=archive):
    if not ram_allowed():
        raise RuntimeError("HOLD: memory threshold or measurement unavailable")
    if not SYMBOL.fullmatch(symbol) or kind not in KINDS:
        raise ValueError("Unknown Binance symbol or data kind")
    if path.is_symlink():
        raise ValueError("Research store is a symbolic link")
    with closing(connect(path, read_only=False)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if kind == "klines":
            db.execute("""CREATE TEMP TRIGGER compare_archive_bars BEFORE INSERT ON bars
                WHEN EXISTS (SELECT 1 FROM bars WHERE symbol=NEW.symbol AND stamp=NEW.stamp AND
                       (opening,high,low,close,volume) <> (NEW.opening,NEW.high,NEW.low,NEW.close,NEW.volume))
                BEGIN SELECT RAISE(ABORT,'Conflicting candle in historical archive'); END""")
        else:
            db.execute("""CREATE TEMP TRIGGER compare_archive_trades BEFORE INSERT ON trades
                WHEN EXISTS (SELECT 1 FROM trades WHERE symbol=NEW.symbol AND kind=NEW.kind AND uid=NEW.uid AND
                        (ms,price,volume,buyer_maker) <> (NEW.ms,NEW.price,NEW.volume,NEW.buyer_maker))
                BEGIN SELECT RAISE(ABORT,'Conflicting trade in historical archive'); END""")

        def records():
            for index, record in enumerate(fetch_rows(symbol, day, kind)):
                if index % 16384 == 0 and not ram_allowed():
                    raise RuntimeError("HOLD: memory threshold crossed during import")
                yield (symbol, *record) if kind == "klines" else (symbol, kind, *record)
        command = ("INSERT OR IGNORE INTO bars VALUES (?,?,?,?,?,?,?)" if kind == "klines" else
                   "INSERT OR IGNORE INTO trades VALUES (?,?,?,?,?,?,?)")
        count = db.executemany(command, records()).rowcount
    return count


def bars_from_store(path, symbol, limit=720):
    with closing(connect(Path(path))) as db:
        deadline = monotonic() + .25
        db.set_progress_handler(lambda: int(monotonic() > deadline), 1000)
        result = db.execute("""SELECT stamp,opening,high,low,close,volume FROM bars
                               WHERE symbol=? ORDER BY stamp DESC LIMIT ?""",
                            (symbol, min(720, max(1, limit)))).fetchall()
    return list(reversed(result))


def flow_from_store(path, symbol):
    with closing(connect(Path(path))) as db:
        deadline = monotonic() + .25
        db.set_progress_handler(lambda: int(monotonic() > deadline), 1000)
        for kind in ("aggTrades", "trades"):
            rows = db.execute("""SELECT ms,price,volume,buyer_maker FROM trades
                                 WHERE symbol=? AND kind=? ORDER BY ms DESC LIMIT 5000""",
                              (symbol, kind)).fetchall()
            if rows:
                buy = sum(price * qty for _, price, qty, maker in rows if not maker)
                sell = sum(price * qty for _, price, qty, maker in rows if maker)
                return {"kind": kind, "count": len(rows), "buyer_notional": buy, "seller_notional": sell,
                        "start": rows[-1][0] / 1000, "end": rows[0][0] / 1000,
                        "ticks": [{"time": ms / 1000, "price": price, "quantity": qty}
                                  for ms, price, qty, _ in reversed(rows[:120])]}
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path, help="Separate Quant SQLite file")
    parser.add_argument("symbol")
    parser.add_argument("date", type=date.fromisoformat, nargs="+")
    parser.add_argument("--kind", choices=KINDS, default="klines")
    args = parser.parse_args()
    if len(args.date) > 31:
        parser.error("Import at most 31 UTC days per invocation")
    for day in sorted(set(args.date)):
        print(day, ingest(args.database, args.symbol, day, args.kind))


if __name__ == "__main__":
    main()
