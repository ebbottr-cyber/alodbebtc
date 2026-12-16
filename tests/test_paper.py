import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from time import time
from unittest.mock import patch

from alodbebtc.config import ROOT, Settings
from alodbebtc.markets import BEALOD, ETRE, D, Quote, Signal
from alodbebtc.paper import Paper


class PaperTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.settings = Settings(ROOT / "settings.toml")
        self.path = Path(folder.name) / "test.sqlite3"
        self.paper = Paper(self.path, self.settings.risks)
        self.now = int(time())
        self.intervals = {"etre": 60, "bealod": 30}

    def spot(self, asset, price, age=0, pair="pool"):
        return Quote(asset, asset, pair, D(price), D(price), self.now + age, D(100000))

    def futures(self, price, age=0):
        return Quote("BTCUSDT", "BTCUSDT", "BTCUSDT", D(price), D(price), self.now + age)

    def dashboard(self, engine):
        return self.paper.dashboard(self.intervals)[engine]

    def test_spot_stop_persistence_and_isolated_accounts(self):
        self.paper.step("bealod", [self.spot("MEME", "1")],
                        {"MEME": Signal("long", "test", self.now)}, self.now, 30)
        position = self.dashboard("bealod")["positions"][0]
        self.assertEqual(D(position["margin"]), D(200))
        self.assertEqual(D(self.dashboard("etre")["account"]["cash"]), D(10000))
        self.paper = Paper(self.path, self.settings.risks)
        self.paper.step("bealod", [self.spot("MEME", ".8", 1, "wrong")], {}, self.now + 1, 30)
        self.assertEqual(len(self.dashboard("bealod")["positions"]), 1)
        self.paper.step("bealod", [self.spot("MEME", ".8", 2)], {}, self.now + 2, 30)
        data = self.dashboard("bealod")
        self.assertFalse(data["positions"])
        self.assertEqual(data["fills"][0]["reason"], "Zarar durdur")
        self.assertEqual(D(data["fills"][0]["pnl"]), D(data["account"]["cash"]) - 10000)

    def test_stale_quote_ignored_and_max_positions_applied(self):
        quotes = [self.spot(str(n), "1") for n in range(5)] + [self.spot("stale", "1", -30)]
        signals = {q.asset: Signal("long", "test", self.now) for q in quotes}
        self.paper.step("bealod", quotes, signals, self.now, 30)
        result = self.dashboard("bealod")
        self.assertEqual([r["asset"] for r in result["positions"]], ["0", "1", "2"])
        self.assertNotIn("stale", [q["asset"] for q in result["market"]["watch"]])

    def test_realized_daily_stop_blocks_new_positions(self):
        quotes = [self.spot(str(n), "1") for n in range(3)]
        self.paper.step("bealod", quotes, {q.asset: Signal("long", "test", self.now) for q in quotes},
                        self.now, 30)
        down = [self.spot(q.asset, ".2", 1) for q in quotes]
        down.append(self.spot("new", "1", 1))
        self.paper.step("bealod", down, {"new": Signal("long", "test", self.now + 1)}, self.now + 1, 30)
        result = self.dashboard("bealod")
        self.assertFalse(result["positions"])
        self.assertEqual(result["market"]["status"], "paused")

    def test_futures_short_and_same_cycle_deduplication(self):
        day = self.now // 86400 * 86400
        signal = {"BTCUSDT": Signal("short", "ETRE test", day)}
        self.paper.step("etre", [self.futures("100")], signal, self.now, 60)
        self.assertEqual(self.dashboard("etre")["positions"][0]["direction"], "short")
        self.paper.step("etre", [self.futures("90", 1)],
                        {"BTCUSDT": Signal("flat", "ETRE test", day)}, self.now + 1, 60)
        self.paper.step("etre", [self.futures("90", 2)], signal, self.now + 2, 60)
        result = self.dashboard("etre")
        self.assertFalse(result["positions"])
        self.assertGreater(D(result["account"]["realized"]), 0)
        self.assertEqual(len(result["fills"]), 2)

    def test_does_not_overwrite_foreign_database(self):
        path = self.path.parent / "legacy.sqlite3"
        with closing(sqlite3.connect(path)) as legacy:
            legacy.execute("CREATE TABLE legacy(value)")
        with self.assertRaises(ValueError):
            Paper(path, self.settings.risks)


class MarketTests(unittest.TestCase):
    def setUp(self):
        self.settings = Settings(ROOT / "settings.toml")

    def test_etre_upstream_votes_both_ways(self):
        samples = {
            name: {"mumlar": [{"t": (31 - d) * 86400000, "c": "100"} for d in (7, 14, 30)],
                   "son_fiyat": mark, "gunler": [7, 14, 30], "simdi_ms": 31 * 86400000, "min_oy": 1}
            for name, mark in [("buy", 110), ("sell", 90), ("flat", 100)]
        }
        call = subprocess.run([sys.executable, "-I", str(ROOT / "etre/strategy.py")],
                              input=json.dumps(samples), capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(call.stdout), {"buy": "long", "sell": "short", "flat": "belirsiz"})

    def test_etre_uses_closed_binance_candles(self):
        now = 1770000020
        cutoff = now // 86400 * 86400000
        rows = [[None, None, None, None, "100" if day else "110",
                 None, cutoff - day * 86400000 - 1] for day in (0, 7, 14, 30)]
        book = [{"symbol": "BTCUSDT", "bidPrice": "109", "askPrice": "111", "time": now * 1000}]
        with patch("alodbebtc.markets.public_data", side_effect=[book, rows]), patch(
            "alodbebtc.markets.time", return_value=now
        ):
            quotes, signals = ETRE(self.settings).poll({})
        self.assertEqual(quotes[0].mid, D(110))
        self.assertEqual(signals["BTCUSDT"].side, "long")

    def test_bealod_discovers_and_filters_solana_pools(self):
        mint = "A" * 38 + "pump"
        boosts = [{"chainId": "solana", "tokenAddress": mint}]
        liquid = {
            "chainId": "solana", "baseToken": {"address": mint, "symbol": "MEME"},
            "pairAddress": "pool", "priceUsd": "0.01",
            "liquidity": {"usd": "75000"}, "volume": {"m5": 6000},
            "priceChange": {"m5": "3"}, "txns": {"m5": {"buys": 90, "sells": 30}},
        }
        illiquid = {**liquid, "pairAddress": "small", "liquidity": {"usd": 30}}
        with patch("alodbebtc.markets.public_data", side_effect=[boosts, [illiquid, liquid]]):
            quotes, signals = BEALOD(self.settings).poll({})
        self.assertEqual(quotes[0].pair, "pool")
        self.assertEqual(signals[mint].side, "long")


if __name__ == "__main__":
    unittest.main()
