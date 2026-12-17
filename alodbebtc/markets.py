import json
import subprocess
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from decimal import Decimal, InvalidOperation
from time import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .config import ROOT

BINANCE = "https://fapi.binance.com"
D = Decimal


def retry_delay(headers, default=60):
    value = (headers or {}).get("Retry-After", "")
    if value.isascii() and value.isdecimal() and len(value) < 10:
        return max(default, int(value))
    try:
        deadline = parsedate_to_datetime(value)
        if deadline.tzinfo is None:
            deadline = deadline.replace(tzinfo=UTC)
        return max(default, int((deadline - datetime.now(UTC)).total_seconds()) + 1)
    except (ValueError, TypeError, OverflowError):
        return default


def amount(value):
    number = D(str(value))
    if not number.is_finite() or abs(number) > D("1e15"):
        raise ValueError("Invalid market number")
    return number


def public_data(url, *, payload=None, timeout=7):
    headers = {"User-Agent": "ALODBEBTC/0.1", "Accept": "application/json"}
    if payload is not None:
        headers["Content-Type"] = "application/json"
    request = Request(url, data=json.dumps(payload).encode() if payload is not None else None,
                      headers=headers)
    with urlopen(request, timeout=timeout) as response:
        body = response.read(2_000_001)
    if len(body) > 2_000_000:
        raise ValueError("Market response too large")
    return json.loads(body, parse_float=D)


@dataclass(frozen=True)
class PoolTransition:
    from_pair: str
    counter_mint: str
    slot: int
    max_exit_qty: Decimal
    sell_until: int | None = None


@dataclass(frozen=True)
class Quote:
    asset: str
    symbol: str
    pair: str
    bid: Decimal
    ask: Decimal
    observed: int
    liquidity: Decimal | None = None
    change: Decimal | None = None
    volume: Decimal | None = None
    buy_ratio: Decimal | None = None
    source_at: int | None = None
    entry_verified_until: int | None = None
    transition: PoolTransition | None = None

    @property
    def mid(self):
        return (self.bid + self.ask) / 2


@dataclass(frozen=True)
class Signal:
    side: str
    rule: str
    cycle: int


class ETRE:
    def __init__(self, settings):
        self.settings = settings
        self.cycle = None
        self.directions = {}

    def poll(self, positions):
        symbols = set(self.settings.symbols) | set(positions)
        rows = public_data(BINANCE + "/fapi/v1/ticker/bookTicker")
        observed = int(time())
        quotes = []
        for row in rows:
            if row.get("symbol") not in symbols:
                continue
            try:
                bid, ask = amount(row["bidPrice"]), amount(row["askPrice"])
                stamp = int(row["time"])
                if not 0 < bid <= ask or not 0 <= observed * 1000 - stamp <= 15000:
                    continue
            except (KeyError, ValueError, InvalidOperation, TypeError):
                continue
            symbol = row["symbol"]
            quotes.append(Quote(symbol, symbol, symbol, bid, ask, observed, source_at=stamp // 1000))

        cycle = observed // 86400 * 86400
        if self.cycle != cycle:
            self.directions = {}
            self.cycle = cycle
        if quotes and any(q.asset not in self.directions for q in quotes if q.asset in self.settings.symbols):
            self._read_trend(quotes, cycle)
        signals = {
            q.asset: Signal("flat" if self.directions[q.asset] == "belirsiz" else self.directions[q.asset],
                            "ETRE · 7/14/30 gün", cycle)
            for q in quotes if self.directions.get(q.asset) in {"long", "short", "belirsiz"}
        }
        signals.update({asset: Signal("flat", "Sembol evrenden çıkarıldı", cycle)
                        for asset in positions if asset not in self.settings.symbols})
        return quotes, signals

    def _read_trend(self, quotes, cycle):
        request = {}
        for quote in quotes:
            if quote.asset not in self.settings.symbols or quote.asset in self.directions:
                continue
            url = BINANCE + "/fapi/v1/klines?" + urlencode({
                "symbol": quote.asset, "interval": "1h", "limit": 745, "endTime": cycle * 1000 - 1,
            })
            try:
                rows = public_data(url)
                cutoff = cycle * 1000
                closes = {int(row[6]) + 1: str(amount(row[4])) for row in rows if int(row[6]) < cutoff}
                required = [cutoff - day * 86400 * 1000 for day in (0, 7, 14, 30)]
                if any(timestamp not in closes or D(closes[timestamp]) <= 0 for timestamp in required):
                    continue
                request[quote.asset] = {
                    "mumlar": [{"t": stamp, "c": closes[stamp]} for stamp in required[1:]],
                    "son_fiyat": float(closes[cutoff]),
                    "gunler": [7, 14, 30],
                    "simdi_ms": cutoff,
                    "min_oy": 1,
                }
            except (OSError, ValueError, TypeError, IndexError, InvalidOperation):
                # A delayed or incomplete daily candle set should be retried independently.
                continue
        if not request:
            return
        result = subprocess.run(
            [sys.executable, "-I", str(ROOT / "etre" / "strategy.py")],
            input=json.dumps(request), capture_output=True, text=True, timeout=4, check=True,
        )
        self.directions.update(json.loads(result.stdout))
