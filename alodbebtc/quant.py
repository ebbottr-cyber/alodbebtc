"""Quant views over proof-backed paper records and optional research sources."""
from pathlib import Path
from threading import BoundedSemaphore
from time import time
import re
import sqlite3
import tomllib
import unicodedata

from .navy import Cached, all_sum, envelope
from .navy_fx import rate_at
from .quant_analytics import clean_bars, drawdown, indicators, pair_correlation, volume_profile, walk_forward
from .quant_data import SYMBOL, bars_from_store, flow_from_store, number, ram_allowed
from .quant_providers import PublicExchange, read_fundamentals, read_whales
from .v7 import MarketSource, age, array, is_number, load_json, paper_only, sanitize_row

MARKETS = {"etre": ("ETRE", "Binance USD-M", "USDT"), "bealod": ("BEALOD","Solana Meme Coin","USD"),
           "bist": ("BIST","İstanbul","TRY"), "nasdaq": ("NASDAQ","NASDAQ","USD"),
           "nyse": ("NYSE","NYSE","USD"), "xetra": ("XETRA","Xetra","EUR")}
COST = re.compile(r"\d{1,3}(?:\.\d{1,3})?")
SYMBOL_EXPORT = re.compile(r"[A-Za-z0-9./:_-]{1,48}")
SECTIONS = {"overview","market","liquidity","whales","analysis","correlation","backtest","analyst","sources","models"}
ERRORS = (OSError, ValueError, TypeError, KeyError, AttributeError, ImportError, sqlite3.Error)
WORK = BoundedSemaphore(1)


def configure(path):
    with Path(path).open("rb") as stream:
        data = tomllib.load(stream).get("quant",{})
    for key in ("archive_database","fundamentals","whales"):
        if key in data and not Path(data[key]).is_absolute():
            raise ValueError(f"Quant {key} mutlak yol olmalıdır")
    for name, value in data.get("bars",{}).items():
        if name not in MARKETS or not Path(value).is_absolute():
            raise ValueError("Quant bar kaynağı geçersiz")
    for name, record in data.get("engines",{}).items():
        if name not in {"nyse","xetra"} or set(record) != {"snapshot","heartbeat"}:
            raise ValueError("Quant harici motor kaynağı geçersiz")
        if any(not Path(filename).is_absolute() for filename in record.values()):
            raise ValueError("Quant motor yolları mutlak olmalıdır")
    for name, options in data.get("ccxt",{}).items():
        if name not in MARKETS or set(options) != {"name","symbol"}:
            raise ValueError("Quant CCXT kaynağı yalnızca piyasa adı ve sembol kabul eder")
        PublicExchange(**options)
    if path := data.get("archive_database"):
        if Path(path).name.casefold() in {"alodbebtc.sqlite3","navy-events.sqlite3"}:
            raise ValueError("Quant arşivi ayrı bir veritabanı olmalıdır")
    if symbol := data.get("archive_symbol"):
        if not SYMBOL.fullmatch(symbol):
            raise ValueError("Quant arşiv sembolü geçersiz")
    return data


def market_export(path, market, now):
    raw = load_json(path)
    paper_only(raw)
    stamp = raw.get("observed_at")
    step, symbol = raw.get("interval_seconds"), raw.get("asset")
    if (raw.get("kind") != "quant_bars" or raw.get("market") != market or age(now, stamp) is None
            or type(step) is not int or not 60 <= step <= 86400
            or not isinstance(symbol,str) or not SYMBOL_EXPORT.fullmatch(symbol)
            or raw.get("currency") != MARKETS[market][2]):
        raise ValueError("Unverified Quant OHLCV")
    rows = array(raw,"rows",720)
    return stamp, step, symbol, clean_bars(rows, min(stamp, now), step), "Doğrulanmış piyasa dışa aktarımı"


def money_value(value):
    try:
        return number(value)
    except (TypeError, ValueError, OverflowError):
        return None


def normalize(text):
    return "".join(char for char in unicodedata.normalize("NFKD", text.casefold().replace("ı","i"))
                   if not unicodedata.combining(char))


def basis_points(params, key, default):
    raw = params.get(key, [default])[0]
    if not COST.fullmatch(raw):
        raise ValueError("Geçersiz işlem maliyeti")
    return float(raw) / 10000


class Quant:
    def __init__(self, navy, paper=None, intervals=None, config=None, clock=time):
        self.navy, self.paper, self.intervals, self.config, self.clock = navy, paper, intervals or {}, config or {}, clock
        self.legacy = Cached(lambda: paper.dashboard(self.intervals) if paper else {}, 20)
        self.extra = {key: MarketSource(key, self.config.get("engines",{}).get(key), clock=clock)
                      for key in ("nyse","xetra")}
        self.series = {key: Cached(lambda key=key: self.load_series(key), 25) for key in MARKETS}
        self.book = {key: PublicExchange(**value) for key, value in self.config.get("ccxt",{}).items()
                     if key in MARKETS}
        self.live_book = {key: Cached(value.read, 30) for key, value in self.book.items()}
        self.whales = Cached(lambda: read_whales(self.config["whales"],self.clock()), 60)
        self.fundamentals = Cached(lambda: read_fundamentals(self.config["fundamentals"],self.clock()), 300)
        self.flow = Cached(lambda: flow_from_store(self.config["archive_database"],
                                                   self.config.get("archive_symbol","BTCUSDT")), 30)

    def load_series(self, key):
        now = self.clock()
        if path := self.config.get("bars",{}).get(key):
            return market_export(path,key,now)
        if key == "etre" and (path := self.config.get("archive_database")):
            symbol = self.config.get("archive_symbol","BTCUSDT")
            rows = bars_from_store(path,symbol)
            if rows:
                return rows[-1][0] + 60, 60, symbol, clean_bars(rows,now,60), "Binance Public Data · USD-M 1m"
        if key == "etre":
            quote = self.navy.quotes.get("freqai")
            snapshot = quote.read() if quote else None
            if snapshot and snapshot[2].startswith("Binance USDⓈ-M") and key == "etre":
                stamp, rows, provider = snapshot
                bars = [(r.get("time"),r.get("open"),r.get("high"),r.get("low"),r.get("close"),r.get("volume"))
                        for r in rows if r.get("close") is not None]
                if bars:
                    symbol = next(r["asset"] for r in rows if r.get("close") is not None)
                    return stamp, 900, symbol, clean_bars(bars,now,900), provider
        return None

    def market_status(self, key, external, legacy):
        label, exchange, unit = MARKETS[key]
        source = legacy.get(key,{})
        base = {"market":key,"name":label,"exchange":exchange,"currency":unit,"state":"UNKNOWN",
                "data_status":"UNAVAILABLE","equity":None,"open_positions":None,"history":[]}
        if source:
            state = source["market"]
            observed = state.get("updated")
            freshness = "FRESH" if observed and state["status"] in {"ready","paused"} else "STALE" if observed else "UNAVAILABLE"
            return {**base,"state":"LEDGER_OBSERVED" if observed else "UNKNOWN","data_status":freshness,
                    "observed_at":observed,"equity":money_value(source.get("equity")),
                    "open_positions":len(source["positions"]),
                    "maximum":source.get("risk",{}).get("max_positions"),
                    "history":[{"time":p["bucket"],"value":money_value(p["value"])}
                               for p in source.get("history",()) if "value" in p],
                    "source":"ETRE/BEALOD paper defteri"}
        if key in self.extra:
            source = self.extra[key].snapshot()
        elif key in external:
            source = external[key]
        if not source:
            return base
        verified = source.get("currency") == unit
        account = source.get("account",{}) if verified else {}
        return {**base,"state":source["status"],"data_status":source["data_status"],
                "observed_at":source.get("data_at"),"equity":account.get("equity"),
                "daily_pnl":account.get("daily_pnl"),"open_positions":account.get("open_positions"),
                "maximum":source.get("max_positions"),"history":[{"time":p["bucket"],"value":p["value"]}
                                                                  for p in source.get("history",())] if verified else [],
                "source":"Paper motoru anlık görüntüsü"}

    def market_list(self):
        external = self.navy.v7.dashboard()["markets"]
        legacy = self.legacy.read() or {}
        return [self.market_status(key,external,legacy) for key in MARKETS]

    def answer(self, question, now):
        q = normalize(question[:250])
        result = {"topic":None,"answer":"Desteklenen konular portföy, strateji, motorlar, Binance riski, BEALOD, modeller ve son 24 saat hataları.","rows":[]}
        if "neden" in q and "bealod" in q:
            engine = (self.legacy.read() or {}).get("bealod",{})
            market = engine.get("market",{})
            details = [{**sanitize_row(row,("asset","risk_status","data_status","strategy_name","decision_at")),
                        "reason": row.get("reasons",[None])[0] if isinstance(row.get("reasons"),list)
                        and row["reasons"] and isinstance(row["reasons"][0],str) else None}
                       for row in engine.get("decisions",[])[:10]]
            result.update(topic="BEALOD",answer=market.get("detail") or "Doğrulanmış BEALOD kararı yok.",rows=details)
        elif "zarar" in q or "portfoy" in q:
            markets = self.navy.read("markets",{})["data"]
            rows = [{"market":key,"currency":sample.get("currency"),"daily_pnl":sample["account"]["daily_pnl"]}
                    for key,sample in markets.items() if sample["data_status"] == "FRESH"
                    and is_number(sample.get("account",{}).get("daily_pnl"))]
            result.update(topic="Portföy",rows=rows,answer=("Aşağıda kaynakların raporladığı günlük PnL katkıları var. "
                          "Nedensellik için işlem ve piyasa olaylarının eşleşmesi gerekir." if rows else
                          "Günlük PnL katkısını doğrulayacak güncel kayıt yok."))
        elif "strateji" in q:
            rows = self.navy.read("optimization",{})["data"] or []
            rows = [item for item in rows if is_number(item.get("profit_factor"))
                    and is_number(item.get("out_of_sample"))]
            result.update(topic="Stratejiler",rows=rows,answer="Araştırma kayıtlarında ölçülen karşılaştırmalar. Piyasa ve dönem eşleşmeden en iyi strateji seçilemez." if rows else "Karşılaştırılabilir strateji kaydı yok.")
        elif "risk" in q or "pozisyon" in q:
            rows = [row for row in self.navy.read("risk",{})["data"]["markets"] if row["market"] == "freqai"]
            result.update(topic="Binance riski",rows=rows,answer="FREQAI risk verisi ve etkin limit. Bayat veya eksik kayıtlar risk kararına temel oluşturmaz.")
        elif "model" in q or "egitim" in q:
            data = self.navy.read("models",{})["data"] or []
            rows = [r for r in data if r.get("state") in {"FAILED","HOLD","PENDING_VALIDATION"}]
            result.update(topic="Modeller",rows=rows,answer="Doğrulama veya yeniden inceleme bekleyen modeller." if rows else "Yeniden eğitim gereğini kanıtlayan kayıt yok.")
        elif "hata" in q or "24 saat" in q:
            events = self.navy.read("events",{"limit":["100"]})["data"] or {}
            rows = [r for r in events.get("rows",[]) if now - 86400 <= r["last_at"] <= now and r["type"] != "PAPER_TRADE"]
            result.update(topic="24 saat",rows=rows,answer="Son 24 saatte panel günlüğünde gözlenen olaylar." if rows else "Erişilebilir panel günlüğünde son 24 saate ait hata kaydı bulunamadı.")
        elif "motor" in q or "piyasa" in q:
            result.update(topic="Motorlar",answer="Motorların kaynak durumları. Çalışma ve veri tazeliği ayrı gözlemlerdir.",rows=self.market_list())
        return envelope(result,now,"Sistem kayıtları","RECORDED" if result["rows"] else "UNAVAILABLE")

    def read(self, part, params):
        now = self.clock()
        key = params.get("market",["etre"])[0]
        if key not in MARKETS:
            raise ValueError("Bilinmeyen Quant piyasası")
        if part == "overview":
            markets = self.market_list()
            rates = self.navy.fx.read() or {}
            for item in markets:
                rate = rate_at(rates,item["currency"],now)
                item["fx"] = rate
                item["equity_usd"] = (item["equity"] * rate["usd_per_unit"] if rate and
                                      item["data_status"] == "FRESH" and is_number(item["equity"]) else None)
            total = all_sum([item["equity_usd"] for item in markets])
            portfolio = {"equity":total, "open_positions":all_sum([item["open_positions"] if item["data_status"] == "FRESH"
                                                                  else None for item in markets]),
                         "drawdown":{item["market"]:drawdown([point["value"] for point in item["history"]
                                                              if is_number(point["value"])]) for item in markets}}
            return envelope({"markets":markets,"portfolio":portfolio,
                             "execution":{"paper":True,"shadow":True,"research":True,"live_orders":False,
                                          "manual_endpoint":None},"system":self.navy.read("system",{})["data"]},
                            now,"V7 ve Quant kaynakları","MIXED")
        if part == "analyst":
            return self.answer(params.get("q",[""])[0],now)
        if part == "models":
            return envelope({"registry":self.navy.read("models",{})["data"],
                             "training":self.navy.read("training",{})["data"],"automatic_promotion":False},now,"AI Akademi V5")
        if part == "whales":
            report = self.whales.read()
            return envelope(report[1],now,"Solana SHADOW transfer kayıtları",
                            "FRESH" if age(now,report[0]) <= 300 else "STALE",report[0]) if report else envelope(None,now,"Solana SHADOW transfer kayıtları")
        if part == "sources":
            result = self.fundamentals.read()
            return envelope({"fundamentals":result[1] if result else None,
                             "archive_enabled":bool(self.config.get("archive_database")),
                             "ohlcv_markets":sorted(self.config.get("bars",{})),
                             "ccxt_markets":sorted(self.live_book)},now,"Quant veri sağlayıcıları",
                            "RECORDED" if result else "MIXED",result[0] if result else None)
        if part == "liquidity":
            book = self.live_book[key].read() if key in self.live_book else None
            if book and age(now,book["read_at"]) is not None and now - book["read_at"] > 75:
                book = None
            flow = self.flow.read() if key == "etre" else None
            exchange_age = age(now,book.get("exchange_at")) if book else None
            freshness = ("FRESH" if exchange_age is not None and exchange_age <= 75 else
                         "RECORDED" if book or flow else "UNAVAILABLE")
            return envelope({"book":book,"flow":flow},now,"CCXT ve Binance arşivi",freshness,
                            book.get("exchange_at") if book else flow["end"] if flow else None)
        if part in {"backtest","correlation"}:
            if not WORK.acquire(blocking=False):
                return envelope(None,now,"Quant araştırması","HOLD")
            try:
                if not ram_allowed() or self.navy.ops.shared_lock(now)["status"] == "PRESENT":
                    return envelope(None,now,"RAM veya Akademi kilidi","HOLD")
                if part == "correlation":
                    series = {name: cache.read() for name,cache in self.series.items()}
                    matrix = []
                    for first,a in series.items():
                        for second,b in series.items():
                            value, count = pair_correlation(a[3],b[3],a[1]) if a and b and a[1] == b[1] else (None,0)
                            matrix.append({"left":first,"right":second,"correlation":value,"aligned_returns":count})
                    return envelope(matrix,now,"Ortak zamanlı log getirileri","RECORDED" if any(r["correlation"] is not None for r in matrix) else "UNAVAILABLE")
                series = self.series[key].read()
                result = walk_forward(series[3],series[1],basis_points(params,"fee","5"),basis_points(params,"slippage","3")) if series else None
                return envelope(result,now,"Walk-forward · sonraki mum açılışı")
            finally:
                WORK.release()
        series = self.series[key].read()
        if not series:
            return envelope(None,now,"OHLCV")
        stamp, step, symbol, rows, source = series
        contiguous = rows
        for index in range(len(rows)-1,0,-1):
            if rows[index][0]-rows[index-1][0] != step:
                contiguous = rows[index:]
                break
        legacy = (self.legacy.read() or {}).get(key,{})
        candle_at = {item[0] for item in rows}
        positions = [{field:money_value(pos.get(field)) for field in ("entry","stop","target")}
                     for pos in legacy.get("positions",()) if pos.get("asset") == symbol]
        markers = [{"time":int(fill["ts"]) // step * step,"side":"BUY" if
                    (fill["direction"] == "long") == (fill["action"] == "Açılış") else "SELL"}
                   for fill in reversed(legacy.get("fills",())) if fill.get("asset") == symbol and
                   type(fill.get("ts")) is int and int(fill["ts"]) // step * step in candle_at]
        data = {"asset":symbol,"market":key,"paper_positions":positions,"paper_markers":markers,"currency":MARKETS[key][2],"interval_seconds":step,
                "candles":[dict(zip(("time","open","high","low","close","volume"),row)) for row in rows],
                "metrics":indicators(contiguous),"volume_profile":volume_profile(rows),"contiguous_bars":len(contiguous),
                "sample_drawdown":drawdown([p[4] for p in rows]) if len(rows) >= 2 else None}
        fresh = bool(rows) and 0 <= now - (rows[-1][0] + step) <= step * 2
        return envelope(data,now,source,"FRESH" if fresh else "RECORDED" if rows else "UNAVAILABLE",stamp)
