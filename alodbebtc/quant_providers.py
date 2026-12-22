"""Credential-free CCXT reads and validated research exports."""
import re
from threading import Lock
from time import monotonic, time

from .markets import retry_delay
from .quant_data import number
from .v7 import age, array, load_json, paper_only, sanitize_row

EXCHANGES = {"binanceusdm", "kraken", "coinbase"}
SYMBOL = re.compile(r"[A-Z0-9]{2,16}/[A-Z0-9]{2,12}(?::[A-Z0-9]{2,12})?")
ADDRESS = re.compile(r"[1-9A-HJ-NP-Za-km-z]{32,44}")


class PublicExchange:
    def __init__(self, name, symbol):
        if name not in EXCHANGES or not SYMBOL.fullmatch(symbol):
            raise ValueError("Unsupported CCXT market")
        self.name = name
        self.symbol = symbol
        self.client = None
        self.lock = Lock()
        self.next_request = 0
        self.sample = None

    def read(self):
        if not self.lock.acquire(blocking=False):
            return self.sample
        try:
            if monotonic() < self.next_request:
                return self.sample
            self.next_request = monotonic() + 30
            import ccxt

            try:
                return self._load(ccxt)
            except (ccxt.BaseError, OSError, ValueError, TypeError, KeyError, IndexError):
                self.sample = None
                retry = retry_delay(getattr(self.client, "last_response_headers", None), 60)
                self.next_request = monotonic() + min(retry, 3600)
                return None
        finally:
            self.lock.release()

    def _load(self, ccxt):
        if self.client is None:
            self.client = getattr(ccxt, self.name)({"enableRateLimit": True, "timeout": 3500, "requests_trust_env": True,
                                                    "options": {"fetchCurrencies": False}})
        book = self.client.fetch_order_book(self.symbol, 20)
        bids = positive_levels(book["bids"])
        asks = positive_levels(book["asks"])
        if not bids or not asks or bids[0][0] > asks[0][0]:
            raise ValueError("Invalid order book")
        read_at = time()
        output = {"provider": "CCXT · " + self.name, "symbol": self.symbol,
                  "bids": bids, "asks": asks, "spread": asks[0][0] - bids[0][0],
                  "exchange_at": book["timestamp"] / 1000 if book.get("timestamp") else None,
                  "read_at": read_at}
        for flag, method, field, result_key in (
            ("fetchTicker","fetch_ticker","last","price"),
            ("fetchTicker","fetch_ticker","baseVolume","base_volume"),
            ("fetchFundingRate","fetch_funding_rate","fundingRate","funding"),
            ("fetchOpenInterest","fetch_open_interest","openInterestAmount","open_interest"),
        ):
            if not self.client.has.get(flag):
                continue
            try:
                if flag == "fetchTicker":
                    if result_key == "price":
                        ticker = self.client.fetch_ticker(self.symbol)
                    raw = ticker.get(field) if ticker else None
                else:
                    raw = getattr(self.client, method)(self.symbol).get(field)
                output[result_key] = number(raw) if raw is not None else None
            except (ccxt.RateLimitExceeded, ccxt.DDoSProtection):
                raise
            except (ccxt.BaseError, ValueError, TypeError):
                output[result_key] = None
                if result_key == "price":
                    ticker = None
        self.sample = output
        return output


def positive_levels(rows):
    levels = []
    for item in rows[:20]:
        price, volume = map(number, item[:2])
        if price <= 0 or volume < 0:
            raise ValueError("Invalid order book level")
        levels.append([price, volume])
    return levels


def read_whales(path, now):
    raw = load_json(path)
    paper_only(raw)
    stamp = raw.get("observed_at")
    if raw.get("kind") != "solana_transfers" or age(now, stamp) is None:
        raise ValueError("Unverified Solana export")
    mint = raw.get("mint", "")
    if not isinstance(mint, str) or not ADDRESS.fullmatch(mint):
        raise ValueError("Invalid Solana mint")
    wallets = {}
    for row in array(raw, "holders", 100):
        wallet = row.get("wallet", "")
        if isinstance(wallet, str) and ADDRESS.fullmatch(wallet):
            balance = number(row["token_balance"])
            if balance >= 0:
                wallets[wallet] = balance
    graph = {}
    edges = {}
    seen = set()
    for row in array(raw, "transfers", 300):
        origin, target = row.get("from"), row.get("to")
        identity = row.get("id")
        at = row.get("at")
        if (not all(isinstance(key,str) and ADDRESS.fullmatch(key) for key in (origin,target))
                or not isinstance(identity,str) or not 0 < len(identity) <= 140 or identity in seen
                or origin == target or age(now, at) is None or at > stamp):
            continue
        qty = number(row["quantity"])
        if qty <= 0:
            continue
        seen.add(identity)
        graph.setdefault(origin,set()).add(target)
        graph.setdefault(target,set()).add(origin)
        edge = edges.setdefault((origin,target), {"source":origin,"target":target,"quantity":0,"count":0})
        edge["quantity"] += qty
        edge["count"] += 1
    components = {}
    for wallet in sorted(graph):
        if wallet in components:
            continue
        pending = [wallet]
        while pending:
            node = pending.pop()
            if node not in components:
                components[node] = wallet
                pending.extend(graph[node])
    return stamp, {"mint":mint, "scope":"SHADOW", "transfer_count":len(seen),
                   "nodes":[{"id":wallet, "balance":wallets.get(wallet),
                             "cluster":components.get(wallet,wallet), "peers":len(graph.get(wallet,()))}
                            for wallet in sorted(wallets.keys() | graph.keys())],
                   "links":list(edges.values()), "liquidity":sanitize_row(raw, ("liquidity_usd","net_flow_usd"))}


def read_fundamentals(path, now):
    raw = load_json(path)
    paper_only(raw)
    stamp = raw.get("observed_at")
    if raw.get("kind") != "public_fundamentals" or age(now, stamp) is None:
        raise ValueError("Unverified fundamentals export")
    allowed = ("asset","date","period","sector","country","provider","indicator","value","currency",
               "revenue","net_income","assets","liabilities","operating_cash_flow","event")
    return stamp, [sanitize_row(row,allowed) for row in array(raw,"rows",200)]
