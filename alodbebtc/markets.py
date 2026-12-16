import json
import subprocess
import sys
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from time import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .config import MINT, ROOT

DEX = "https://api.dexscreener.com"
BINANCE = "https://fapi.binance.com"
D = Decimal


def amount(value):
    number = D(str(value))
    if not number.is_finite() or abs(number) > D("1e15"):
        raise ValueError("Invalid market number")
    return number


def public_data(url):
    request = Request(url, headers={"User-Agent": "ALODBEBTC/0.1", "Accept": "application/json"})
    with urlopen(request, timeout=7) as response:
        body = response.read(2_000_001)
    if len(body) > 2_000_000:
        raise ValueError("Market response too large")
    return json.loads(body, parse_float=D)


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

    @property
    def mid(self):
        return (self.bid + self.ask) / 2


@dataclass(frozen=True)
class Signal:
    side: str
    rule: str
    cycle: int


class BEALOD:
    def __init__(self, settings):
        self.settings = settings

    def poll(self, positions):
        configured = self.settings.mints
        discovered = configured or [
            row["tokenAddress"] for row in public_data(DEX + "/token-boosts/latest/v1")
            if row.get("chainId") == "solana"
            and isinstance(row.get("tokenAddress"), str)
            and MINT.fullmatch(row["tokenAddress"])
            and row["tokenAddress"].endswith("pump")
        ]
        universe = list(dict.fromkeys([*positions, *discovered]))[:30]
        if not universe:
            return [], {}
        rows = public_data(DEX + "/tokens/v1/solana/" + ",".join(universe))
        observed = int(time())
        quotes = {}
        for row in rows:
            try:
                quote = self._quote(row, observed)
            except (KeyError, ValueError, InvalidOperation, TypeError):
                continue
            if quote.asset not in universe:
                continue
            if quote.asset in positions and quote.pair != positions[quote.asset]:
                continue
            current = quotes.get(quote.asset)
            if current is None or quote.liquidity > current.liquidity:
                quotes[quote.asset] = quote
        ranked = sorted(quotes.values(), key=lambda quote: quote.liquidity, reverse=True)
        signals = {
            quote.asset: Signal("long", "Likidite ve alım momentumu", observed)
            for quote in ranked if self._entry(quote)
        }
        return ranked, signals

    @staticmethod
    def _quote(row, observed):
        if row["chainId"] != "solana":
            raise ValueError("Wrong network")
        token = row["baseToken"]
        price = amount(row["priceUsd"])
        liquidity = amount(row["liquidity"]["usd"])
        volume = amount((row.get("volume") or {}).get("m5", 0))
        changes = row.get("priceChange") or {}
        change = amount(changes["m5"]) if changes.get("m5") is not None else None
        transactions = (row.get("txns") or {}).get("m5") or {}
        buys = amount(transactions.get("buys", 0))
        sells = amount(transactions.get("sells", 0))
        if price <= 0 or liquidity < 0 or volume < 0 or min(buys, sells) < 0:
            raise ValueError("Invalid pool statistics")
        ratio = buys / (buys + sells) if buys + sells else D(0)
        return Quote(token["address"], str(token["symbol"])[:22], row["pairAddress"],
                     price, price, observed, liquidity, change, volume, ratio)

    def _entry(self, quote):
        limits = self.settings.bealod
        return (
            quote.liquidity >= D(limits["minimum_liquidity"])
            and quote.volume >= D(limits["minimum_volume_5m"])
            and quote.buy_ratio >= D(limits["minimum_buy_ratio"])
            and quote.change is not None
            and D(limits["minimum_change_5m"]) <= quote.change <= D(limits["maximum_change_5m"])
        )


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
                if not 0 < bid <= ask or not 0 <= observed * 1000 - int(row["time"]) <= 15000:
                    continue
            except (KeyError, ValueError, InvalidOperation, TypeError):
                continue
            symbol = row["symbol"]
            quotes.append(Quote(symbol, symbol, symbol, bid, ask, observed))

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
