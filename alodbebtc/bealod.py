import os
from collections import deque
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
from .bealod_adaptive import candidates as adaptive_candidates
from .bealod_adaptive import evaluate_adaptive
from .config import MINT
from .markets import D, Quote, Signal, amount, public_data, retry_delay
from .pump_curve import CurveReader
from .pump_swap import TOKEN_PROGRAMS, PumpSwap, can_follow, curve_for_mint, is_canonical_pool
from .pumpportal import SIGNATURE

DEX = "https://api.dexscreener.com"
GECKO_POOLS = "https://api.geckoterminal.com/api/v2/networks/solana/pools/"
SOLANA = "https://api.mainnet-beta.solana.com"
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
    def __init__(self, label, requests_per_minute=None):
        self.label = label
        self.lock = Lock()
        self.retry_at = 0
        self.requests_per_minute = requests_per_minute
        self.requests = deque()

    def _available(self, now):
        while self.requests and now - self.requests[0] >= 60:
            self.requests.popleft()
        return self.requests_per_minute - len(self.requests)

    def available(self):
        with self.lock:
            now = time()
            if now < self.retry_at:
                return 0
            return self._available(now) if self.requests_per_minute is not None else float("inf")

    def read(self, url, **options):
        with self.lock:
            now = time()
            if now < self.retry_at:
                raise DataIssue(f"{self.label} hız sınırı")
            if self.requests_per_minute is not None:
                if not self._available(now):
                    raise DataIssue(f"{self.label} tarama kotası doldu")
                self.requests.append(now)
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
    transition_from: str | None = None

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
    amount_usd: D
    wallet: str | None
    signature: str | None


def trade_activity(trades, quote, created_at, now):
    # Group by transaction so multi-leg swaps cannot inflate counts.
    unique = {}
    for trade in trades:
        if trade.anomalous or not trade.signature or not trade.wallet:
            continue
        previous = unique.get(trade.signature)
        if previous is None or trade.amount_usd > previous.amount_usd:
            unique[trade.signature] = trade
    if not unique:
        return None

    threshold = max(D(1000), quote.liquidity / 100)
    whales = sorted((t for t in unique.values() if t.amount_usd >= threshold),
                    key=lambda t: (t.amount_usd, t.stamp), reverse=True)
    by_slot = {}
    early_wallets = set()
    early_window_visible = created_at is not None and 0 <= now - created_at <= PRICE_MAX_AGE
    for trade in unique.values():
        if trade.sell:
            continue
        by_slot.setdefault(trade.slot, set()).add(trade.wallet)
        if early_window_visible and 0 <= trade.stamp - created_at <= 90:
            early_wallets.add(trade.wallet)
    return {
        "samples": len(unique),
        "large_buys": sum(not t.sell for t in whales),
        "large_sells": sum(t.sell for t in whales),
        "large_threshold_usd": threshold,
        "largest_same_slot_buyers": max((len(wallets) for wallets in by_slot.values()), default=0),
        "early_buyers": len(early_wallets) if early_window_visible else None,
        "largest_trades": [{"wallet": t.wallet, "signature": t.signature, "slot": t.slot,
                            "ts": t.stamp, "side": "sell" if t.sell else "buy", "volume_usd": t.amount_usd}
                           for t in whales[:8]],
    }


class BEALOD:
    def __init__(self, settings, pump_candidates=None):
        self.settings = settings
        self.pump_candidates = pump_candidates
        self.counterfactual_targets = None
        self.gecko = Feed("GeckoTerminal", requests_per_minute=12)
        self.rpc = Feed("Solana RPC")
        self.rpc_url = os.environ.get("ALODBEBTC_SOLANA_RPC_URL") or SOLANA
        rpc_location = urlsplit(self.rpc_url)
        if (rpc_location.scheme != "https" or not rpc_location.hostname
                or rpc_location.username or rpc_location.password or rpc_location.fragment):
            raise ValueError("Solana RPC URL must be HTTPS")
        self.curves = CurveReader(self.rpc_url, Feed("Solana curve RPC").read)
        migration = Feed("PumpSwap doğrulama")
        self.pump_swap = PumpSwap(lambda payload: migration.read(self.rpc_url, payload=payload))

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
        curve_events = {mint: pump[mint] for mint in candidates if mint in pump}
        rows = public_data(DEX + "/tokens/v1/solana/" + ",".join(candidates))
        observed = int(time())
        pools = {}
        for row in rows:
            try:
                mint = row["baseToken"]["address"]
                if mint not in candidates or (mint in research and research[mint] != row["pairAddress"]):
                    continue
                previous_pair = positions.get(mint)
                different_pair = previous_pair is not None and previous_pair != row["pairAddress"]
                if different_pair and row.get("dexId") != "pumpswap":
                    continue
            except DATA_ERRORS:
                continue
            try:
                candidate = self._candidate(row, observed)
            except DATA_ERRORS:
                candidates[mint]["data_status"] = "DEX havuz verisi eksik veya geçersiz"
                continue
            if different_pair:
                if not can_follow(mint, candidate.counter_mint, previous_pair, candidate.quote.pair):
                    continue
                candidate = replace(candidate, transition_from=previous_pair)
            current = pools.get(mint)
            if (current is None or (candidate.transition_from and not current.transition_from)
                    or (bool(candidate.transition_from) == bool(current.transition_from)
                        and candidate.quote.liquidity > current.quote.liquidity)):
                pools[mint] = candidate
        ranked = [
            (item, Decision("Açık pozisyon", "Çıkış kotasyonu izleniyor")
             if item.quote.asset in positions else Decision("Karşı olgu", "Yalnızca gözlem")
             if item.quote.asset in research else self._entry_decision(item, observed))
            for item in pools.values()
        ]
        # Shadow only: never alter ranking, signals or execution authorization.
        adaptive_shadow = {}
        for item, decision in ranked:
            if item.quote.asset in positions or item.quote.asset in research:
                continue
            try:
                results = adaptive_candidates(item.quote, item.context, self.settings.bealod, observed)
                adaptive_shadow[item.quote.asset] = {
                    "mode": "SHADOW_ONLY",
                    "strategies": {name: {"eligible": result.eligible, "reason": result.reason}
                                   for name, result in results.items()},
                }
            except DATA_ERRORS:
                adaptive_shadow[item.quote.asset] = {"mode": "SHADOW_ONLY", "status": "INVALID_DATA"}
        ranked.sort(key=lambda pair: (
            pair[0].quote.asset not in positions, not pair[1].eligible, pair[0].quote.asset not in research,
            -(pair[1].score or D(0)) if pair[1].eligible else D(0),
            -pair[0].quote.liquidity,
        ))
        urgent = sum(q.quote.asset in positions or decision.eligible or q.quote.asset in research
                     for q, decision in ranked)
        limit = min(self.gecko.available(), max(6, len(positions)), urgent + 2)
        queued = ranked[:limit]
        # Curve metadata is informational. Preserve the RPC window for trading checks.
        curve_samples = self.curves.cached(curve_events) if urgent else self.curves.read(curve_events)
        quotes, signals, watch = [], {}, {}
        with ThreadPoolExecutor(max_workers=5) as pool:
            for verified, signal, row in pool.map(self._verify, queued, repeat(positions)):
                watch[row["asset"]] = row
                if verified is not None:
                    quotes.append(verified)
                if signal is not None:
                    signals[row["asset"]] = signal
        for item, decision in ranked[limit:]:
            row = item.watch(decision)
            if not limit:
                row.update(data_status="GeckoTerminal taraması beklemede", risk_status="Fiyat doğrulanamadı")
            watch[item.quote.asset] = row
        watch.update({mint: row for mint, row in candidates.items() if mint not in watch})
        for mint, row in watch.items():
            if mint in adaptive_shadow:
                row["adaptive_shadow"] = adaptive_shadow[mint]
            if mint in research:
                row["research_only"] = True
                row["risk_status"] = "Yalnızca karşı olgu gözlemi"
            event = pump.get(mint)
            if event:
                row["discovery"] = {**event, "curve_sample": curve_samples.get(mint)}
                if event["kind"] == "migrate" and mint in positions and mint not in pools:
                    row["risk_status"] = "Geçiş bildirildi · giriş havuzunda fiyat bekleniyor"
        return quotes, signals, list(watch.values())

    def _entry_decision(self, item, observed):
        # Explicit opt-in; existing verification and paper ledger remain authoritative.
        evaluator = evaluate_adaptive if os.environ.get("ALODBEBTC_BEALOD_V3_PAPER") == "1" else evaluate
        return evaluator(item.quote, item.context, self.settings.bealod, observed)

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
            now = int(time())
            trade, recent_sell, trades = self._trades(payload, candidate, now)
        except DataIssue as error:
            row.update(data_status=str(error), risk_status="Fiyat doğrulanamadı")
            return None, None, row
        except DATA_ERRORS:
            row.update(data_status="İşlem verisi eksik veya geçersiz", risk_status="Fiyat doğrulanamadı")
            return None, None, row

        quote = replace(dex, bid=trade.price, ask=trade.price, source_at=trade.stamp)
        row.update(price=trade.price, source_at=trade.stamp, data_status="İşlem fiyatı doğrulandı")
        row["trade_activity"] = trade_activity(trades, dex, candidate.context.created_at, now)
        current_position = dex.asset in positions
        canonical = is_canonical_pool(dex.asset, candidate.counter_mint, dex.pair)
        if canonical and (current_position or decision.eligible) and recent_sell is not None:
            origin = candidate.transition_from or curve_for_mint(dex.asset)
            evidence = self.pump_swap.verify(quote, candidate.counter_mint, origin, trade.slot)
            if evidence is None or int(time()) > recent_sell + PRICE_MAX_AGE:
                row.update(price=None if current_position else trade.price,
                           source_at=None if current_position else trade.stamp,
                           risk_status="PumpSwap rezerv kanıtı eksik")
                return None if current_position else quote, None, row
            evidence = replace(evidence, sell_until=recent_sell + PRICE_MAX_AGE)
            quote = replace(quote, transition=evidence)
            row["pump_swap_proof"] = asdict(evidence)
        elif canonical and current_position:
            row.update(price=None, source_at=None, risk_status="PumpSwap satışı doğrulanamadı")
            return None, None, row

        if current_position:
            row["risk_status"] = "PumpSwap çıkış havuzu doğrulandı" if candidate.transition_from else "Açık pozisyon"
        elif not decision.eligible:
            row["risk_status"] = "Giriş koşulu oluşmadı"
        elif recent_sell is None:
            row["risk_status"] = "Yakın zamanda satış doğrulanamadı"
        else:
            try:
                row["holder_risk"] = self._mint_risk(dex.asset, trade.slot)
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
                volume = amount(attrs["volume_in_usd"])
                if not 0 <= now - stamp <= PRICE_MAX_AGE or volume < MIN_TRADE_USD:
                    continue
                price = amount(attrs["price_from_in_usd" if sell else "price_to_in_usd"])
                slot = attrs["block_number"]
                if price <= 0 or type(slot) is not int or slot <= 0:
                    continue
                wallet = attrs.get("tx_from_address")
                signature = attrs.get("tx_hash")
                trades.append(Trade(stamp, slot, price, sell, attrs.get("is_anomalous") is not False, volume,
                                    wallet if isinstance(wallet, str) and MINT.fullmatch(wallet) else None,
                                    signature if isinstance(signature, str) and SIGNATURE.fullmatch(signature) else None))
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
        return trade, recent_sell, trades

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
        accounts = self._rpc_result(
            "getMultipleAccounts", [list(balances), {**options, "encoding": "jsonParsed",
                                                   "minContextSlot": minimum_slot}], minimum_slot
        )
        if not isinstance(accounts, list) or len(accounts) != len(balances):
            raise DataIssue("Token hesap sahipliği doğrulanamadı")
        owners = {}
        for account in accounts:
            if not isinstance(account, dict) or account["owner"] not in TOKEN_PROGRAMS:
                raise DataIssue("Token hesap sahipliği doğrulanamadı")
            parsed = account["data"]["parsed"]
            info = parsed["info"]
            owner = info["owner"]
            if (parsed["type"] != "account" or info["mint"] != mint or info["state"] != "initialized"
                    or not isinstance(owner, str) or not MINT.fullmatch(owner)):
                raise DataIssue("Token hesap sahipliği doğrulanamadı")
            owners[owner] = owners.get(owner, 0) + self._raw_units(info["tokenAmount"]["amount"])
        ranking = sorted(owners.values(), reverse=True)
        if not 0 < sum(ranking) <= supply:
            raise DataIssue("Sahip bakiyeleri arzla uyuşmuyor")
        if ranking[0] > supply * MAX_SINGLE_ACCOUNT or sum(ranking[:10]) > supply * MAX_TOP_TEN:
            raise DataIssue("Aynı sahipte yüksek token yoğunlaşması")
        return {"accounts": len(accounts), "owners": len(owners),
                "max_owner_pct": D(ranking[0]) * 100 / supply,
                "top_ten_owner_pct": D(sum(ranking[:10])) * 100 / supply}

    def _rpc_result(self, method, params, minimum_slot):
        try:
            response = self.rpc.read(self.rpc_url, payload={"jsonrpc": "2.0", "id": 1,
                                                            "method": method, "params": params})
        except DataIssue as error:
            raise DataIssue(f"{method} · {error}") from None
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
