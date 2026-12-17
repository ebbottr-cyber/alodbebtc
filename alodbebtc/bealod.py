import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from decimal import InvalidOperation
from itertools import repeat
from threading import Lock
from time import time
from urllib.error import HTTPError
from urllib.parse import urlsplit

from .bealod_strategy import VERSION, Decision, PoolContext, evaluate
from .config import MINT
from .markets import D, Quote, Signal, amount, public_data, retry_delay
from .pump_curve import CurveReader

DEX = "https://api.dexscreener.com"
GECKO_POOLS = "https://api.geckoterminal.com/api/v2/networks/solana/pools/"
SOLANA = "https://api.mainnet-beta.solana.com"
TOKEN_PROGRAMS = {
    "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
    "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb",
}
METADATA_EXTENSIONS = {"metadataPointer", "tokenMetadata"}
PRICE_MAX_AGE = 120
MAX_PRICE_DIFF = D("0.10")
MIN_TRADE_USD = D("5")
MAX_TOP_TEN = D("0.50")
MAX_SINGLE_ACCOUNT = D("0.20")
DATA_ERRORS = (OSError, ValueError, KeyError, TypeError, AttributeError, InvalidOperation)


class DataIssue(ValueError):
    """A market data check failed, with a label safe to show in the panel."""


class Feed:
    def __init__(self, label):
        self.label = label
        self.lock = Lock()
        self.retry_at = 0

    def read(self, url, **options):
        with self.lock:
            if time() < self.retry_at:
                raise DataIssue(f"{self.label} hız sınırı")
        try:
            return public_data(url, timeout=5, **options)
        except HTTPError as error:
            if error.code in (418, 429):
                with self.lock:
                    self.retry_at = max(self.retry_at, time() + retry_delay(error.headers))
                raise DataIssue(f"{self.label} hız sınırı") from None
            raise DataIssue(f"{self.label} HTTP {error.code}") from None
        except (OSError, ValueError):
            raise DataIssue(f"{self.label} verisi okunamadı") from None


@dataclass(frozen=True)
class Candidate:
    quote: Quote
    counter_mint: str
    context: PoolContext

    def watch(self, decision):
        q = self.quote
        strategy = {**asdict(decision), **asdict(self.context), "version": VERSION,
                    "change_5m": q.change, "volume_5m": q.volume, "buy_ratio": q.buy_ratio,
                    "score": decision.score}
        return {
            "asset": q.asset, "symbol": q.symbol, "observed": q.observed, "dex_price": q.mid,
            "price": None, "source_at": None, "liquidity": q.liquidity, "volume": q.volume,
            "change": q.change, "data_status": "Kontrol sırası", "risk_status": "Beklemede",
            "signal": None, "strategy": strategy,
        }


@dataclass(frozen=True)
class Trade:
    stamp: int
    slot: int
    price: D
    sell: bool
    anomalous: bool


class BEALOD:
    def __init__(self, settings, pump_candidates=None):
        self.settings = settings
        self.pump_candidates = pump_candidates
        self.counterfactual_targets = None
        self.gecko = Feed("GeckoTerminal")
        self.rpc = Feed("Solana RPC")
        self.rpc_url = os.environ.get("ALODBEBTC_SOLANA_RPC_URL") or SOLANA
        rpc_location = urlsplit(self.rpc_url)
        if (rpc_location.scheme != "https" or not rpc_location.hostname
                or rpc_location.username or rpc_location.password or rpc_location.fragment):
            raise ValueError("Solana RPC URL must be HTTPS")
        self.curves = CurveReader(self.rpc_url, Feed("Solana curve RPC").read)

    def poll(self, positions):
        # Open mints take priority even if the discovery feed is unavailable.
        candidates = {mint: {"asset": mint, "symbol": mint[:8], "price": None,
                             "data_status": "Havuz verisi yok", "risk_status": "Giriş kapalı"}
                      for mint in self.settings.mints}
        for mint in positions:
            candidates.setdefault(mint, {"asset": mint, "symbol": mint[:8], "price": None,
                                         "data_status": "Açık pozisyon havuzu bulunamadı",
                                         "risk_status": "Giriş kapalı"})
        pump = self.pump_candidates() if self.pump_candidates is not None else {}
        due = self.counterfactual_targets() if self.counterfactual_targets is not None else {}
        if not self.settings.mints:
            for mint in pump:
                candidates.setdefault(mint, {"asset": mint, "symbol": mint[:8], "price": None,
                                             "data_status": "Havuz verisi bekleniyor",
                                             "risk_status": "Giriş kapalı"})
            try:
                for row in public_data(DEX + "/token-boosts/latest/v1"):
                    if not isinstance(row, dict) or row.get("chainId") != "solana":
                        continue
                    mint = row.get("tokenAddress")
                    if isinstance(mint, str) and MINT.fullmatch(mint) and mint.endswith("pump"):
                        candidates.setdefault(mint, {"asset": mint, "symbol": mint[:8], "price": None,
                                                     "data_status": "Havuz verisi yok", "risk_status": "Giriş kapalı"})
            except DATA_ERRORS:
                if not candidates and not due:
                    raise
        research = {mint: pair for mint, pair in due.items() if mint not in candidates}
        for mint in research:
            candidates[mint] = {"asset": mint, "symbol": mint[:8], "price": None, "research_only": True,
                                "data_status": "Karşı olgu havuzu bekleniyor", "risk_status": "Yalnızca gözlem"}
        if research:
            ranked_mints = list(positions) + list(research) + list(candidates)
            candidates = {mint: candidates[mint] for mint in list(dict.fromkeys(ranked_mints))[:30]}
        else:
            candidates = dict(list(candidates.items())[:30])
        if not candidates:
            return [], {}, []
        curve_samples = self.curves.read({mint: pump[mint] for mint in candidates if mint in pump})
        rows = public_data(DEX + "/tokens/v1/solana/" + ",".join(candidates))
        observed = int(time())
        pools = {}
        for row in rows:
            try:
                mint = row["baseToken"]["address"]
                matching_pair = positions.get(mint) or research.get(mint)
                if mint not in candidates or (matching_pair and row["pairAddress"] != matching_pair):
                    continue
            except DATA_ERRORS:
                continue
            try:
                candidate = self._candidate(row, observed)
            except DATA_ERRORS:
                candidates[mint]["data_status"] = "DEX havuz verisi eksik veya geçersiz"
                continue
            current = pools.get(mint)
            if current is None or candidate.quote.liquidity > current.quote.liquidity:
                pools[mint] = candidate
        ranked = [
            (item, Decision("Açık pozisyon", "Çıkış kotasyonu izleniyor")
             if item.quote.asset in positions else Decision("Karşı olgu", "Yalnızca gözlem")
             if item.quote.asset in research else evaluate(item.quote, item.context, self.settings.bealod, observed))
            for item in pools.values()
        ]
        ranked.sort(key=lambda pair: (
            pair[0].quote.asset not in positions, pair[0].quote.asset not in research, not pair[1].eligible,
            -(pair[1].score or D(0)) if pair[1].eligible else D(0),
            -pair[0].quote.liquidity,
        ))
        queued = ranked[:10]
        quotes, signals, watch = [], {}, {}
        with ThreadPoolExecutor(max_workers=5) as pool:
            for verified, signal, row in pool.map(self._verify, queued, repeat(positions)):
                watch[row["asset"]] = row
                if verified is not None:
                    quotes.append(verified)
                if signal is not None:
                    signals[row["asset"]] = signal
        for item, decision in ranked[10:]:
            watch[item.quote.asset] = item.watch(decision)
        watch.update({mint: row for mint, row in candidates.items() if mint not in watch})
        for mint, row in watch.items():
            if mint in research:
                row["research_only"] = True
                row["risk_status"] = "Yalnızca karşı olgu gözlemi"
            event = pump.get(mint)
            if event:
                row["discovery"] = {**event, "curve_sample": curve_samples.get(mint)}
                if event["kind"] == "migrate" and mint in positions and mint not in pools:
                    row["risk_status"] = "Geçiş bildirildi · giriş havuzunda fiyat bekleniyor"
        return quotes, signals, list(watch.values())

    @staticmethod
    def _candidate(row, observed):
        if row["chainId"] != "solana":
            raise ValueError("Wrong network")
        token = row["baseToken"]
        mint, counter_mint, pair = token["address"], row["quoteToken"]["address"], row["pairAddress"]
        if not all(MINT.fullmatch(address) for address in (mint, counter_mint, pair)) or mint == counter_mint:
            raise ValueError("Invalid pool identity")
        price = amount(row["priceUsd"])
        liquidity = amount(row["liquidity"]["usd"])
        if price <= 0 or liquidity <= 0:
            raise ValueError("Invalid price or liquidity")
        volume = change = ratio = count = None
        try:
            volume = amount(row["volume"]["m5"])
            change = amount(row["priceChange"]["m5"])
            trades = row["txns"]["m5"]
            buys, sells = amount(trades["buys"]), amount(trades["sells"])
            if min(volume, buys, sells) < 0 or change < -100 or buys % 1 or sells % 1:
                raise ValueError("Invalid five-minute statistics")
            count = int(buys + sells)
            ratio = buys / count if count else D(0)
        except DATA_ERRORS:
            volume = change = ratio = count = None
        quote = Quote(mint, str(token.get("symbol") or mint[:8])[:22], pair, price, price,
                      observed, liquidity, change, volume, ratio)
        created = row.get("pairCreatedAt")
        created = created // 1000 if type(created) is int and created > 0 else None
        hourly_volume = hourly_change = None
        try:
            hourly_volume = amount(row["volume"]["h1"])
            hourly_change = amount(row["priceChange"]["h1"])
            if hourly_volume < 0 or hourly_change < -100:
                raise ValueError("Invalid hourly statistics")
        except DATA_ERRORS:
            hourly_volume = hourly_change = None
        return Candidate(quote, counter_mint, PoolContext(created, hourly_volume, hourly_change, count))

    def _verify(self, entry, positions):
        candidate, decision = entry
        dex = candidate.quote
        row = candidate.watch(decision)
        try:
            payload = self.gecko.read(f"{GECKO_POOLS}{dex.pair}/trades")
            trade, recent_sell = self._trades(payload, candidate, int(time()))
        except DataIssue as error:
            row.update(data_status=str(error), risk_status="Fiyat doğrulanamadı")
            return None, None, row
        except DATA_ERRORS:
            row.update(data_status="İşlem verisi eksik veya geçersiz", risk_status="Fiyat doğrulanamadı")
            return None, None, row

        quote = replace(dex, bid=trade.price, ask=trade.price, source_at=trade.stamp)
        row.update(price=trade.price, source_at=trade.stamp, data_status="İşlem fiyatı doğrulandı")
        if dex.asset in positions:
            row["risk_status"] = "Açık pozisyon"
        elif not decision.eligible:
            row["risk_status"] = "Giriş koşulu oluşmadı"
        elif recent_sell is None:
            row["risk_status"] = "Yakın zamanda satış doğrulanamadı"
        else:
            try:
                self._mint_risk(dex.asset, trade.slot)
            except DataIssue as error:
                row["risk_status"] = str(error)
            except DATA_ERRORS:
                row["risk_status"] = "Mint riski doğrulanamadı"
            else:
                verified_until = recent_sell + PRICE_MAX_AGE
                if int(time()) <= verified_until:
                    row.update(risk_status="Giriş kontrolleri geçti", signal="long", signal_until=verified_until)
                    return replace(quote, entry_verified_until=verified_until), Signal(
                        "long", decision.rule, int(time())
                    ), row
                row["risk_status"] = "Satış gözleminin geçerlilik süresi doldu"
        return quote, None, row

    @staticmethod
    def _trades(payload, candidate, now):
        trades = []
        quote = candidate.quote
        for item in payload["data"]:
            try:
                attrs = item["attributes"]
                sender, receiver = attrs["from_token_address"], attrs["to_token_address"]
                if {sender, receiver} != {quote.asset, candidate.counter_mint}:
                    continue
                sell = sender == quote.asset
                if attrs["kind"] != ("sell" if sell else "buy"):
                    continue
                timestamp = datetime.fromisoformat(attrs["block_timestamp"])
                if timestamp.utcoffset() is None:
                    continue
                stamp = int(timestamp.timestamp())
                if not 0 <= now - stamp <= PRICE_MAX_AGE or amount(attrs["volume_in_usd"]) < MIN_TRADE_USD:
                    continue
                price = amount(attrs["price_from_in_usd" if sell else "price_to_in_usd"])
                slot = attrs["block_number"]
                if price <= 0 or type(slot) is not int or slot <= 0:
                    continue
                trades.append(Trade(stamp, slot, price, sell, attrs.get("is_anomalous") is not False))
            except DATA_ERRORS:
                continue
        if not trades:
            raise DataIssue("Son 120 sn içinde uygun havuz işlemi yok")
        trade = max(trades, key=lambda item: (item.stamp, item.slot))
        if trade.anomalous:
            raise DataIssue("Son işlem anomali işaretli")
        if abs(trade.price - quote.mid) / quote.mid > MAX_PRICE_DIFF:
            raise DataIssue("Fiyat kaynakları uyuşmuyor")
        recent_sell = max((t.stamp for t in trades if t.sell and not t.anomalous
                           and abs(t.price - quote.mid) / quote.mid <= MAX_PRICE_DIFF), default=None)
        return trade, recent_sell

    def _mint_risk(self, mint, minimum_slot):
        options = {"commitment": "confirmed"}
        mint_state = self._rpc_result("getAccountInfo", [mint, {**options, "encoding": "jsonParsed",
                                                               "minContextSlot": minimum_slot}], minimum_slot)
        parsed = mint_state["data"]["parsed"]
        info = parsed["info"]
        if (mint_state["owner"] not in TOKEN_PROGRAMS or parsed["type"] != "mint"
                or info["isInitialized"] is not True):
            raise DataIssue("Mint hesabı doğrulanamadı")
        if info["mintAuthority"] is not None or info["freezeAuthority"] is not None:
            raise DataIssue("Aktif mint veya dondurma yetkisi")
        if mint_state["owner"].startswith("Tokenz") and not isinstance(info["extensions"], list):
            raise DataIssue("Token-2022 uzantıları doğrulanamadı")
        if any(extension["extension"] not in METADATA_EXTENSIONS for extension in info.get("extensions", [])):
            raise DataIssue("Transferi etkileyebilen token uzantısı")
        supply = self._raw_units(info["supply"])
        if not supply:
            raise DataIssue("Token arzı doğrulanamadı")
        holders = self._rpc_result("getTokenLargestAccounts", [mint, options], minimum_slot)
        if not isinstance(holders, list) or not holders or len(holders) > 20:
            raise DataIssue("Token hesapları doğrulanamadı")
        balances = {}
        for row in holders:
            address = row["address"]
            if not MINT.fullmatch(address) or address in balances:
                raise DataIssue("Token hesabı verisi geçersiz")
            balances[address] = self._raw_units(row["amount"])
        largest = sorted(balances.values(), reverse=True)
        if max(largest) <= 0 or sum(largest) > supply:
            raise DataIssue("Token hesapları arzla uyuşmuyor")
        if max(largest) > supply * MAX_SINGLE_ACCOUNT or sum(largest[:10]) > supply * MAX_TOP_TEN:
            raise DataIssue("Token hesaplarında yüksek yoğunlaşma")

    def _rpc_result(self, method, params, minimum_slot):
        response = self.rpc.read(self.rpc_url, payload={"jsonrpc": "2.0", "id": 1,
                                                        "method": method, "params": params})
        if response.get("id") != 1 or "error" in response:
            raise DataIssue("Solana RPC risk verisi döndürmedi")
        result = response["result"]
        slot = result["context"]["slot"]
        if type(slot) is not int or slot < minimum_slot or result["value"] is None:
            raise DataIssue("Solana RPC risk verisi güncel değil")
        return result["value"]

    @staticmethod
    def _raw_units(value):
        if not isinstance(value, str) or not value.isascii() or not value.isdecimal() or len(value) > 20:
            raise ValueError("Invalid raw token units")
        return int(value)
